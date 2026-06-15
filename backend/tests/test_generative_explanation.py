import json
import sys
import unittest
from pathlib import Path
from urllib import error


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.generative_explanation import GenerativeExplanationEngine


ORDER = {
    "order_id": "TEST-AI-1",
    "store_location": "Koramangala",
    "lens_type": "Single Vision",
    "lens_index": "1.56",
    "coating": "Standard",
    "current_status": "Lab Processing",
    "allowed_status_transitions": ["Coating"],
    "remaining_hours": 6,
    "sla_breached": False,
    "breach_probability": 0.88,
    "predicted_risk_level": "HIGH",
    "predicted_total_tat_hours": 55,
    "predicted_remaining_tat_hours": 12,
    "predicted_completion_at": "2026-06-16T12:00:00",
    "predicted_sla_variance_hours": 7,
    "hours_in_current_stage": 14,
    "qc_failed_count": 0,
    "prediction_reason": "The order is delayed in lab processing.",
    "recommended_action": "Escalate the lab owner.",
    "inventory_fulfillment": {
        "fulfillment_type": "LOCAL_STOCK",
        "reservation_status": "CONSUMED",
        "source_stores": ["Koramangala"],
        "demand_intelligence": {
            "stockout_risk": "LOW",
            "predicted_30_day_units": 4,
            "recommended_reorder_units": 0,
        },
    },
    "operational_assistance": {
        "actions": ["Escalate the stage owner."],
        "rationale": ["The stage has exceeded 12 hours."],
    },
}


class FakeGenerativeEngine(GenerativeExplanationEngine):
    def __init__(self, response=None, failure=None):
        super().__init__(model="test-model")
        self.response = response
        self.failure = failure

    def _request(self, method, path, payload=None):
        if self.failure:
            raise self.failure
        return self.response


class GenerativeExplanationTest(unittest.TestCase):
    def test_returns_grounded_ollama_json(self) -> None:
        generated = {
            "executive_summary": "The order needs lab attention.",
            "risk_explanation": "Stage time and predicted risk are elevated.",
            "recommended_actions": ["Contact the lab owner."],
            "watch_signals": ["Remaining SLA hours"],
            "confidence_note": (
                "Synthetic demonstration data; validate with an operator."
            ),
        }
        engine = FakeGenerativeEngine(
            {
                "model": "test-model",
                "response": json.dumps(generated),
            }
        )

        result = engine.explain_order(ORDER)

        self.assertEqual(result["generation_source"], "OLLAMA")
        self.assertFalse(result["fallback_used"])
        self.assertEqual(result["recommended_actions"], ["Contact the lab owner."])
        self.assertEqual(
            result["grounded_facts"]["current_status"],
            "Lab Processing",
        )

    def test_falls_back_honestly_when_ollama_is_unavailable(self) -> None:
        engine = FakeGenerativeEngine(
            failure=error.URLError("offline"),
        )

        result = engine.explain_order(ORDER)

        self.assertEqual(
            result["generation_source"],
            "DETERMINISTIC_FALLBACK",
        )
        self.assertTrue(result["fallback_used"])
        self.assertIn("unavailable", result["confidence_note"])


if __name__ == "__main__":
    unittest.main()
