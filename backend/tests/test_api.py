import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.alert_engine import AlertEngine
from app.inventory_engine import InventoryEngine
from app.order_engine import OrderEngine
from tests.asgi_client import request
import app.main as main_module


class ApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        temp_path = Path(self.temp_dir.name)
        orders_path = temp_path / "orders.csv"
        history_path = temp_path / "history.csv"
        inventory_path = temp_path / "inventory.csv"
        reservations_path = temp_path / "reservations.csv"

        shutil.copy2(
            PROJECT_ROOT / "backend" / "data" / "orders.csv",
            orders_path,
        )
        shutil.copy2(
            PROJECT_ROOT / "backend" / "data" / "order_status_history.csv",
            history_path,
        )
        shutil.copy2(
            PROJECT_ROOT / "backend" / "data" / "inventory.csv",
            inventory_path,
        )

        order_engine = OrderEngine()
        order_engine.orders_path = orders_path
        order_engine.history_path = history_path
        order_engine.inventory_engine = InventoryEngine(
            inventory_path,
            reservations_path,
        )
        main_module.order_engine = order_engine
        self.order_engine = order_engine
        main_module.inventory_engine = order_engine.inventory_engine
        main_module.alert_engine = AlertEngine(
            dispatch_history_path=temp_path / "alerts.csv"
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_order_api_enforces_workflow_and_returns_ai_outputs(self) -> None:
        status, created = request(
            main_module.app,
            "POST",
            "/orders",
            {
                "customer_name": "API Test",
                "store_location": "Koramangala",
                "order_source": "Store",
                "frame": "FRAME-API",
                "lens_type": "Single Vision",
                "lens_index": "1.56",
                "coating": "Standard",
                "left_sphere": -2,
                "right_sphere": -1,
                "created_by": "Test",
            },
        )
        self.assertEqual(status, 201)
        self.assertIn("predicted_total_tat_hours", created)
        self.assertIn("breach_probability", created)
        self.assertIn("operational_assistance", created)
        self.assertTrue(created["operational_assistance"]["actions"])
        self.assertEqual(len(created["status_history"]), 1)
        self.assertEqual(
            created["status_history"][0]["status"],
            "Order Created",
        )
        order_id = created["order_id"]

        status, assistance = request(
            main_module.app,
            "GET",
            f"/ai/assist-order/{order_id}",
        )
        self.assertEqual(status, 200)
        self.assertEqual(assistance["order_id"], order_id)
        self.assertIn("guardrail", assistance["assistance"])

        status, recommendations = request(
            main_module.app,
            "GET",
            "/inventory/ai-recommendations",
        )
        self.assertEqual(status, 200)
        self.assertTrue(recommendations)
        self.assertIn("recommended_reorder_units", recommendations[0])

        status, invalid = self._update(order_id, "Lab Processing")
        self.assertEqual(status, 409)
        self.assertIn("Allowed next status", invalid["detail"])

        for next_status in (
            "Inventory Check",
            "Lens Allocation",
            "Lab Processing",
            "Coating",
            "Frame Fitting",
            "Quality Check",
        ):
            status, body = self._update(order_id, next_status)
            self.assertEqual(status, 200, body)

        self.assertGreaterEqual(len(body["status_history"]), 7)
        self.assertIn(
            "reservations",
            body["inventory_fulfillment"],
        )

        status, missing_reason = self._update(order_id, "QC Failed")
        self.assertEqual(status, 409)
        self.assertIn("delay reason", missing_reason["detail"].lower())

        status, rework = self._update(
            order_id,
            "QC Failed",
            delay_reason="Lens coating defect.",
        )
        self.assertEqual(status, 200)
        self.assertEqual(rework["current_status"], "Rework Required")

    def test_delivered_order_is_terminal(self) -> None:
        status, created = request(
            main_module.app,
            "POST",
            "/orders",
            {
                "customer_name": "Terminal Test",
                "store_location": "Koramangala",
                "order_source": "Store",
                "frame": "FRAME-END",
                "lens_type": "Single Vision",
                "lens_index": "1.56",
                "coating": "Standard",
                "left_sphere": -2,
                "right_sphere": -1,
                "created_by": "Test",
            },
        )
        self.assertEqual(status, 201)
        order_id = created["order_id"]

        for next_status in (
            "Inventory Check",
            "Lens Allocation",
            "Lab Processing",
            "Coating",
            "Frame Fitting",
            "Quality Check",
            "Dispatch",
            "Delivered",
        ):
            status, body = self._update(order_id, next_status)
            self.assertEqual(status, 200, body)

        status, body = self._update(order_id, "Inventory Check")
        self.assertEqual(status, 409)
        self.assertIn("Allowed next status: none", body["detail"])

    def test_invalid_status_literal_is_rejected(self) -> None:
        status, body = request(
            main_module.app,
            "PATCH",
            "/orders/EL-1001/status",
            {
                "new_status": "Not A Status",
                "changed_by": "Test",
                "delay_reason": "",
                "notes": "",
            },
        )
        self.assertEqual(status, 422)
        self.assertIn("detail", body)

    def test_integration_health_and_unconfigured_email_test(self) -> None:
        main_module.alert_engine.notification_engine.smtp_host = ""

        status, health = request(
            main_module.app,
            "GET",
            "/integrations/health",
        )
        self.assertEqual(status, 200)
        self.assertIn("ollama", health)
        self.assertFalse(health["email"]["configured"])

        status, body = request(
            main_module.app,
            "POST",
            "/integrations/email/test",
        )
        self.assertEqual(status, 409)
        self.assertIn("Email is not configured", body["detail"])


    def test_breached_order_requires_delay_reason_to_continue(self) -> None:
        status, created = request(
            main_module.app,
            "POST",
            "/orders",
            {
                "customer_name": "Delayed Test",
                "store_location": "Koramangala",
                "order_source": "Store",
                "frame": "FRAME-LATE",
                "lens_type": "Single Vision",
                "lens_index": "1.56",
                "coating": "Standard",
                "left_sphere": -2,
                "right_sphere": -1,
                "created_by": "Test",
            },
        )
        self.assertEqual(status, 201)

        orders = pd.read_csv(self.order_engine.orders_path, dtype=str).fillna("")
        mask = orders["order_id"] == created["order_id"]
        orders.loc[mask, "order_created_at"] = (
            datetime.now() - timedelta(hours=72)
        ).isoformat(timespec="seconds")
        orders.to_csv(self.order_engine.orders_path, index=False)

        status, missing_reason = self._update(
            created["order_id"],
            "Inventory Check",
        )
        self.assertEqual(status, 409)
        self.assertIn("delay reason", missing_reason["detail"].lower())

        status, continued = self._update(
            created["order_id"],
            "Inventory Check",
            delay_reason="Supplier confirmation was delayed.",
        )
        self.assertEqual(status, 200)
        self.assertEqual(continued["current_status"], "Inventory Check")

    def _update(
        self,
        order_id: str,
        status: str,
        delay_reason: str = "",
    ):
        return request(
            main_module.app,
            "PATCH",
            f"/orders/{order_id}/status",
            {
                "new_status": status,
                "changed_by": "Test",
                "delay_reason": delay_reason,
                "notes": "",
            },
        )


if __name__ == "__main__":
    unittest.main()
