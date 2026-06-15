import shutil
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.inventory_engine import InventoryEngine


class InventoryEngineTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        temp_path = Path(self.temp_dir.name)
        inventory_path = temp_path / "inventory.csv"
        reservations_path = temp_path / "reservations.csv"
        shutil.copy2(
            PROJECT_ROOT / "backend" / "data" / "inventory.csv",
            inventory_path,
        )
        self.engine = InventoryEngine(inventory_path, reservations_path)
        self.local_order = {
            "order_id": "TEST-LOCAL",
            "store_location": "Koramangala",
            "lens_type": "Single Vision",
            "lens_index": "1.56",
            "coating": "Standard",
            "left_sphere": -2.0,
            "right_sphere": -1.0,
        }

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_prefers_local_stock_and_identifies_transfer(self) -> None:
        local = self.engine.check_availability(self.local_order)
        remote = self.engine.check_availability(
            {
                **self.local_order,
                "order_id": "TEST-REMOTE",
                "store_location": "HSR Layout",
            }
        )

        self.assertEqual(local["fulfillment_type"], "LOCAL_STOCK")
        self.assertEqual(remote["fulfillment_type"], "INTER_STORE_TRANSFER")
        self.assertEqual(remote["transfer_lead_hours"], 24)
        self.assertEqual(remote["source_stores"], ["Koramangala"])
        self.assertIn("demand_intelligence", local)
        self.assertIn(
            "predicted_30_day_units",
            local["demand_intelligence"],
        )

    def test_ai_inventory_plan_prioritizes_understocked_items(self) -> None:
        recommendations = self.engine.list_ai_recommendations()

        self.assertTrue(recommendations)
        self.assertGreater(recommendations[0]["recommended_reorder_units"], 0)
        self.assertIn(recommendations[0]["priority"], {"HIGH", "MEDIUM"})
        self.assertIn("power_range", recommendations[0])

    def test_reservation_is_idempotent_and_reduces_available_stock(self) -> None:
        availability = self.engine.check_availability(self.local_order)
        inventory_id = availability["matched_inventory"]["left"]["inventory_id"]
        before = self._inventory_item(inventory_id)

        self.engine.reserve_for_order(self.local_order)
        self.engine.reserve_for_order(self.local_order)

        reservations = [
            row
            for row in self.engine.list_reservations()
            if row["order_id"] == self.local_order["order_id"]
        ]
        after = self._inventory_item(inventory_id)

        self.assertEqual(len(reservations), 2)
        self.assertEqual(after["quantity"], before["quantity"])
        self.assertEqual(
            after["available_quantity"],
            before["available_quantity"] - 2,
        )
        fulfillment = self.engine.get_order_fulfillment(
            self.local_order["order_id"]
        )
        self.assertIsNotNone(fulfillment)
        evidence = fulfillment["reservations"][0]
        self.assertEqual(
            evidence["on_hand_at_reservation"],
            before["quantity"],
        )
        self.assertEqual(
            evidence["available_before_reservation"],
            before["available_quantity"],
        )
        self.assertEqual(
            evidence["current_on_hand_quantity"],
            before["quantity"],
        )

    def test_consumption_decrements_on_hand_and_allows_replacement_cycle(self) -> None:
        availability = self.engine.check_availability(self.local_order)
        inventory_id = availability["matched_inventory"]["left"]["inventory_id"]
        before = self._inventory_item(inventory_id)

        self.engine.reserve_for_order(self.local_order)
        consumed = self.engine.consume_for_order(self.local_order["order_id"])
        after_consumption = self._inventory_item(inventory_id)
        replacement = self.engine.reserve_for_order(self.local_order)
        after_replacement = self._inventory_item(inventory_id)

        self.assertEqual(consumed["reservation_status"], "CONSUMED")
        self.assertEqual(after_consumption["quantity"], before["quantity"] - 2)
        consumed_evidence = consumed["reservations"][0]
        self.assertEqual(
            consumed_evidence["current_on_hand_quantity"],
            before["quantity"] - 2,
        )
        self.assertEqual(replacement["reservation_status"], "RESERVED")
        self.assertEqual(
            after_replacement["available_quantity"],
            after_consumption["available_quantity"] - 2,
        )

    def _inventory_item(self, inventory_id: str) -> dict:
        return next(
            row
            for row in self.engine.list_inventory()
            if row["inventory_id"] == inventory_id
        )


if __name__ == "__main__":
    unittest.main()
