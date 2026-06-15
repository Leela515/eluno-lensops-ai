import shutil
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.inventory_engine import InventoryEngine
from app.order_engine import OrderEngine


class OrderInventoryLifecycleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        temp_path = Path(self.temp_dir.name)

        self.orders_path = temp_path / "orders.csv"
        self.history_path = temp_path / "history.csv"
        inventory_path = temp_path / "inventory.csv"
        reservations_path = temp_path / "reservations.csv"

        shutil.copy2(
            PROJECT_ROOT / "backend" / "data" / "orders.csv",
            self.orders_path,
        )
        shutil.copy2(
            PROJECT_ROOT / "backend" / "data" / "order_status_history.csv",
            self.history_path,
        )
        shutil.copy2(
            PROJECT_ROOT / "backend" / "data" / "inventory.csv",
            inventory_path,
        )

        self.engine = OrderEngine()
        self.engine.orders_path = self.orders_path
        self.engine.history_path = self.history_path
        self.engine.inventory_engine = InventoryEngine(
            inventory_path,
            reservations_path,
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_status_transitions_reserve_then_consume_stock(self) -> None:
        created = self.engine.create_order(
            {
                "customer_name": "Inventory Test",
                "store_location": "Koramangala",
                "order_source": "Store",
                "frame": "TEST-FRAME",
                "lens_type": "Single Vision",
                "lens_index": "1.56",
                "coating": "Standard",
                "left_sphere": -2.0,
                "right_sphere": -1.0,
                "created_by": "Test",
            }
        )
        inventory_id = created["inventory_fulfillment"]["matched_inventory"][
            "left"
        ]["inventory_id"]
        before = self._inventory_item(inventory_id)

        inventory_check = self.engine.update_status(
            created["order_id"],
            "Inventory Check",
            "Test",
        )
        allocated = self.engine.update_status(
            inventory_check["order_id"],
            "Lens Allocation",
            "Test",
        )
        self.engine.update_status(
            created["order_id"],
            "Lens Allocation",
            "Test",
        )
        after_allocation = self._inventory_item(inventory_id)
        reservations = [
            row
            for row in self.engine.inventory_engine.list_reservations()
            if row["order_id"] == created["order_id"]
        ]

        self.assertEqual(allocated["inventory_status"], "RESERVED_LOCAL")
        self.assertEqual(len(reservations), 2)
        self.assertEqual(
            after_allocation["available_quantity"],
            before["available_quantity"] - 2,
        )

        processing = self.engine.update_status(
            created["order_id"],
            "Lab Processing",
            "Test",
        )
        after_processing = self._inventory_item(inventory_id)

        self.assertEqual(processing["inventory_status"], "CONSUMED")
        self.assertEqual(after_processing["quantity"], before["quantity"] - 2)

    def _inventory_item(self, inventory_id: str) -> dict:
        return next(
            row
            for row in self.engine.inventory_engine.list_inventory()
            if row["inventory_id"] == inventory_id
        )


if __name__ == "__main__":
    unittest.main()
