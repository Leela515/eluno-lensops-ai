from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from app.notification_engine import NotificationEngine


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
DISPATCH_COLUMNS = [
    "dispatch_id",
    "order_id",
    "alert_type",
    "severity",
    "dispatched_at",
    "delivery_status",
]


class AlertEngine:
    MAX_CRITICAL_ALERTS = 15
    MAX_PREDICTIVE_ALERTS = 10
    PREDICTIVE_PROBABILITY_THRESHOLD = 0.92
    PREDICTIVE_SLA_WINDOW_HOURS = 18
    PREDICTIVE_VARIANCE_THRESHOLD_HOURS = 12
    DISPATCH_COOLDOWN_HOURS = 6

    def __init__(
        self,
        notification_engine: NotificationEngine | None = None,
        dispatch_history_path: Path | None = None,
    ) -> None:
        self.notification_engine = notification_engine or NotificationEngine()
        self.dispatch_history_path = (
            dispatch_history_path or DATA_DIR / "alert_dispatch_history.csv"
        )
        self._ensure_dispatch_history()

    def _ensure_dispatch_history(self) -> None:
        if not self.dispatch_history_path.exists():
            pd.DataFrame(columns=DISPATCH_COLUMNS).to_csv(
                self.dispatch_history_path,
                index=False,
            )

    def _load_dispatch_history(self) -> pd.DataFrame:
        self._ensure_dispatch_history()
        return pd.read_csv(
            self.dispatch_history_path,
            dtype={"order_id": str},
        ).fillna("")

    def _save_dispatch_history(self, history: pd.DataFrame) -> None:
        history.to_csv(self.dispatch_history_path, index=False)

    def generate_alert(self, order: dict) -> dict | None:
        if order.get("current_status") == "Delivered":
            return None

        breached = bool(order.get("sla_breached"))
        probability = float(order.get("breach_probability", 0))
        remaining_hours = float(order.get("remaining_hours", 999))
        sla_variance = float(order.get("predicted_sla_variance_hours", 0))

        if breached:
            alert_type = "SLA_BREACHED"
            severity = "CRITICAL"
            message = "Order has already breached SLA."
            priority_score = 200 + abs(remaining_hours)
        elif (
            probability >= self.PREDICTIVE_PROBABILITY_THRESHOLD
            and (
                remaining_hours <= self.PREDICTIVE_SLA_WINDOW_HOURS
                or sla_variance >= self.PREDICTIVE_VARIANCE_THRESHOLD_HOURS
            )
        ):
            alert_type = "PREDICTED_BREACH"
            severity = "HIGH"
            message = "Order is predicted to breach SLA soon."
            priority_score = (
                probability * 100
                + max(0, self.PREDICTIVE_SLA_WINDOW_HOURS - remaining_hours)
                + max(0, sla_variance)
            )
        else:
            return None

        return {
            "order_id": order["order_id"],
            "alert_type": alert_type,
            "severity": severity,
            "priority_score": round(priority_score, 2),
            "message": message,
            "breach_probability": probability,
            "remaining_hours": remaining_hours,
            "predicted_sla_variance_hours": sla_variance,
            "reason": order.get("prediction_reason"),
            "recommended_action": order.get("recommended_action"),
            "alert_channel": "EMAIL",
            "delivery_status": (
                "READY"
                if self.notification_engine.configured
                else "NOT_CONFIGURED"
            ),
        }

    def generate_alerts(self, orders: list[dict]) -> list[dict]:
        by_order: dict[str, dict] = {}
        for order in orders:
            alert = self.generate_alert(order)
            if alert:
                current = by_order.get(alert["order_id"])
                if (
                    current is None
                    or alert["priority_score"] > current["priority_score"]
                ):
                    by_order[alert["order_id"]] = alert

        critical = sorted(
            (
                alert
                for alert in by_order.values()
                if alert["severity"] == "CRITICAL"
            ),
            key=lambda alert: alert["priority_score"],
            reverse=True,
        )[: self.MAX_CRITICAL_ALERTS]
        predictive = sorted(
            (
                alert
                for alert in by_order.values()
                if alert["severity"] == "HIGH"
            ),
            key=lambda alert: alert["priority_score"],
            reverse=True,
        )[: self.MAX_PREDICTIVE_ALERTS]
        return sorted(
            critical + predictive,
            key=lambda alert: alert["priority_score"],
            reverse=True,
        )

    def _is_in_cooldown(self, alert: dict, history: pd.DataFrame) -> bool:
        matches = history[
            (history["order_id"] == alert["order_id"])
            & (history["alert_type"] == alert["alert_type"])
            & (history["delivery_status"] == "SENT")
        ].copy()
        if matches.empty:
            return False

        dispatched_at = pd.to_datetime(
            matches["dispatched_at"],
            errors="coerce",
        ).dropna()
        if dispatched_at.empty:
            return False
        cutoff = datetime.now() - timedelta(hours=self.DISPATCH_COOLDOWN_HOURS)
        return dispatched_at.max().to_pydatetime() >= cutoff

    def dispatch_alerts(self, orders: list[dict]) -> list[dict]:
        history = self._load_dispatch_history()
        results = []

        for alert in self.generate_alerts(orders):
            if self._is_in_cooldown(alert, history):
                results.append(
                    {
                        **alert,
                        "delivery_status": "SUPPRESSED_COOLDOWN",
                    }
                )
                continue

            delivery = self.notification_engine.send_alert(alert)
            result = {**alert, **delivery}
            results.append(result)

            history_row = {
                "dispatch_id": f"ALERT-{len(history) + 1:06d}",
                "order_id": alert["order_id"],
                "alert_type": alert["alert_type"],
                "severity": alert["severity"],
                "dispatched_at": datetime.now().isoformat(timespec="seconds"),
                "delivery_status": result["delivery_status"],
            }
            history = pd.concat(
                [history, pd.DataFrame([history_row])],
                ignore_index=True,
            )

        self._save_dispatch_history(history)
        return results
