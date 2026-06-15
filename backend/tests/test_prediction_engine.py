import unittest
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.prediction_engine import PredictionEngine


class StubClassifier:
    def __init__(self, probability: float) -> None:
        self.probability = probability

    def predict_proba(self, features):
        return [[1 - self.probability, self.probability]]


class StubTatModel:
    def predict(self, features):
        return [24]


class PredictionEngineRiskBandTest(unittest.TestCase):
    def build_engine(self, probability: float) -> PredictionEngine:
        engine = PredictionEngine.__new__(PredictionEngine)
        engine.breach_model = StubClassifier(probability)
        engine.tat_model = StubTatModel()
        return engine

    @staticmethod
    def build_order() -> dict:
        return {
            "store_location": "Koramangala",
            "lens_type": "Single Vision",
            "lens_index": "1.56",
            "coating": "Standard",
            "supplier_type": "In-House",
            "inventory_available": True,
            "qc_failed_count": 0,
            "current_status": "Order Created",
            "elapsed_hours": 1,
            "remaining_hours": 47,
            "hours_in_current_stage": 1,
            "status_history_count": 1,
            "sla_hours": 48,
            "transfer_lead_hours": 0,
            "sla_breached": False,
        }

    def test_probability_bands_are_calibrated_for_dashboard_use(self) -> None:
        cases = (
            (0.96, "HIGH"),
            (0.95, "HIGH"),
            (0.94, "MEDIUM"),
            (0.75, "MEDIUM"),
            (0.74, "LOW"),
        )

        for probability, expected_risk in cases:
            with self.subTest(probability=probability):
                result = self.build_engine(probability).predict_breach_risk(
                    self.build_order()
                )
                self.assertEqual(result["predicted_risk_level"], expected_risk)

    def test_actual_breach_is_always_critical(self) -> None:
        order = self.build_order()
        order["sla_breached"] = True

        result = self.build_engine(0.10).predict_breach_risk(order)

        self.assertEqual(result["predicted_risk_level"], "CRITICAL")
        self.assertEqual(result["breach_probability"], 1.0)


if __name__ == "__main__":
    unittest.main()
