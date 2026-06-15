import tempfile
import unittest
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.alert_engine import AlertEngine


class FakeNotificationEngine:
    configured = True

    def __init__(self) -> None:
        self.sent = []

    def send_alert(self, alert: dict) -> dict:
        self.sent.append(alert["order_id"])
        return {"channel": "EMAIL", "delivery_status": "SENT"}


def build_order(
    index: int,
    *,
    breached: bool,
    probability: float,
    remaining_hours: float,
    variance: float,
) -> dict:
    return {
        "order_id": f"ORDER-{index:03d}",
        "current_status": "Lab Processing",
        "sla_breached": breached,
        "breach_probability": probability,
        "remaining_hours": remaining_hours,
        "predicted_sla_variance_hours": variance,
        "prediction_reason": "Test risk signal.",
        "recommended_action": "Prioritize order.",
    }


class AlertEngineTest(unittest.TestCase):
    def test_queue_is_ranked_deduplicated_and_capped(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            engine = AlertEngine(
                notification_engine=FakeNotificationEngine(),
                dispatch_history_path=Path(temp_dir) / "dispatch.csv",
            )
            orders = [
                build_order(
                    index,
                    breached=True,
                    probability=1,
                    remaining_hours=-index,
                    variance=20,
                )
                for index in range(1, 31)
            ]
            orders.extend(
                build_order(
                    100 + index,
                    breached=False,
                    probability=0.95,
                    remaining_hours=8,
                    variance=16,
                )
                for index in range(20)
            )
            orders.append(orders[0])

            alerts = engine.generate_alerts(orders)

            self.assertEqual(len(alerts), 25)
            self.assertEqual(
                sum(alert["severity"] == "CRITICAL" for alert in alerts),
                15,
            )
            self.assertEqual(
                sum(alert["severity"] == "HIGH" for alert in alerts),
                10,
            )
            self.assertEqual(
                len({alert["order_id"] for alert in alerts}),
                len(alerts),
            )
            self.assertEqual(
                alerts,
                sorted(
                    alerts,
                    key=lambda alert: alert["priority_score"],
                    reverse=True,
                ),
            )

    def test_dispatch_cooldown_suppresses_repeat_email(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            notification = FakeNotificationEngine()
            engine = AlertEngine(
                notification_engine=notification,
                dispatch_history_path=Path(temp_dir) / "dispatch.csv",
            )
            orders = [
                build_order(
                    1,
                    breached=False,
                    probability=0.98,
                    remaining_hours=4,
                    variance=18,
                )
            ]

            first = engine.dispatch_alerts(orders)
            second = engine.dispatch_alerts(orders)

            self.assertEqual(first[0]["delivery_status"], "SENT")
            self.assertEqual(
                second[0]["delivery_status"],
                "SUPPRESSED_COOLDOWN",
            )
            self.assertEqual(notification.sent, ["ORDER-001"])


if __name__ == "__main__":
    unittest.main()
