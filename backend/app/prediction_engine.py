from pathlib import Path
from datetime import datetime, timedelta
import pandas as pd
import joblib


class PredictionEngine:
    HIGH_RISK_THRESHOLD = 0.95
    MEDIUM_RISK_THRESHOLD = 0.75

    def __init__(self):
        base_dir = Path(__file__).resolve().parent.parent
        breach_model_path = base_dir / "models" / "sla_breach_model.pkl"
        tat_model_path = base_dir / "models" / "tat_regression_model.pkl"
        self.breach_model = joblib.load(breach_model_path)
        self.tat_model = joblib.load(tat_model_path)

    def predict_breach_risk(self, order: dict) -> dict:
        features = self._build_features(order)
        tat_prediction = self._predict_tat(features)

        if order.get("sla_breached") is True:
            return {
                "risk_score": 100,
                "breach_probability": 1.0,
                "predicted_risk_level": "CRITICAL",
                "prediction_reason": "Order has already breached its SLA.",
                "recommended_action": "Immediate escalation required.",
                "model_used": "SLA Override Rule",
                **tat_prediction,
            }

        X = pd.DataFrame([features])

        breach_probability = float(self.breach_model.predict_proba(X)[0][1])
        risk_score = round(breach_probability * 100)

        if breach_probability >= self.HIGH_RISK_THRESHOLD:
            risk_level = "HIGH"
            recommended_action = "Escalate immediately and prioritize procurement/lab processing."
        elif breach_probability >= self.MEDIUM_RISK_THRESHOLD:
            risk_level = "MEDIUM"
            recommended_action = "Monitor closely and follow up with lab or procurement team."
        else:
            risk_level = "LOW"
            recommended_action = "Continue normal workflow."

        return {
            "risk_score": risk_score,
            "breach_probability": round(breach_probability, 2),
            "predicted_risk_level": risk_level,
            "prediction_reason": self._build_reason(features),
            "recommended_action": recommended_action,
            "model_used": "RandomForestClassifier trained on 5,000 historical order snapshots",
            "ai_features": {
                "current_status": features["current_status"],
                "remaining_hours": features["remaining_hours"],
                "hours_in_current_stage": features["hours_in_current_stage"],
                "inventory_available": features["inventory_available"],
                "qc_failed_count": features["qc_failed_count"],
            },
            **tat_prediction,
        }

    def _build_features(self, order: dict) -> dict:
        return {
            "store_location": order.get("store_location"),
            "lens_type": order.get("lens_type"),
            "lens_index": float(order.get("lens_index", 1.60)),
            "coating": order.get("coating"),
            "supplier_type": order.get("supplier_type", "In-House"),
            "inventory_available": bool(order.get("inventory_available", False)),
            "qc_failed_count": int(order.get("qc_failed_count", 0)),
            "current_status": order.get("current_status", "Order Created"),
            "elapsed_hours": float(order.get("elapsed_hours", 0)),
            "remaining_hours": float(order.get("remaining_hours", 0)),
            "hours_in_current_stage": float(order.get("hours_in_current_stage", 0)),
            "status_history_count": int(order.get("status_history_count", 1)),
            "sla_hours": float(order.get("sla_hours", 48)),
            "transfer_lead_hours": float(order.get("transfer_lead_hours", 0)),
        }

    def _predict_tat(self, features: dict) -> dict:
        X = pd.DataFrame([features])
        raw_total_tat = max(0, float(self.tat_model.predict(X)[0]))
        minimum_remaining_by_stage = {
            "Order Created": 12,
            "Inventory Check": 10,
            "Lens Allocation": 8,
            "Lab Processing": 8,
            "Coating": 6,
            "Frame Fitting": 4,
            "Quality Check": 3,
            "Rework Required": 12,
            "Dispatch": 2,
            "Delivered": 0,
        }
        minimum_remaining = minimum_remaining_by_stage.get(
            features["current_status"],
            2,
        )
        minimum_remaining = max(
            minimum_remaining,
            features["transfer_lead_hours"],
        )
        predicted_total_tat = max(
            raw_total_tat,
            features["elapsed_hours"] + minimum_remaining,
        )
        predicted_remaining_tat = max(
            0,
            predicted_total_tat - features["elapsed_hours"],
        )
        predicted_completion_at = datetime.now() + timedelta(
            hours=predicted_remaining_tat
        )
        sla_variance = predicted_total_tat - features["sla_hours"]

        return {
            "predicted_total_tat_hours": round(predicted_total_tat, 1),
            "predicted_remaining_tat_hours": round(predicted_remaining_tat, 1),
            "predicted_completion_at": predicted_completion_at.isoformat(
                timespec="seconds"
            ),
            "predicted_sla_variance_hours": round(sla_variance, 1),
            "raw_model_tat_hours": round(raw_total_tat, 1),
            "tat_model_used": (
                "RandomForestRegressor with workflow-stage completion constraints"
            ),
        }

    def _build_reason(self, features: dict) -> str:
        reasons = []

        if not features["inventory_available"]:
            reasons.append("Inventory is not available in-house.")

        if features["supplier_type"] == "External":
            reasons.append("The order depends on external procurement.")

        if features["qc_failed_count"] > 0:
            reasons.append("Previous QC failure increases rework risk.")

        if features["lens_type"] == "Progressive":
            reasons.append("Progressive lenses historically have longer fulfilment times.")

        if features["remaining_hours"] <= 8:
            reasons.append("Less than eight hours remain against the SLA.")

        if features["hours_in_current_stage"] >= 12:
            reasons.append(
                f"The order has spent {features['hours_in_current_stage']:.1f} hours "
                f"in {features['current_status']}."
            )

        if features["transfer_lead_hours"] > 0:
            reasons.append(
                f"An inter-store transfer adds approximately "
                f"{features['transfer_lead_hours']:.0f} hours."
            )

        if not reasons:
            reasons.append("The model found no major historical breach signals.")

        return " ".join(reasons)
