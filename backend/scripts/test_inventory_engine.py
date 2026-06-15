import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT / "backend"))

from app.inventory_engine import InventoryEngine


def main():
    orders_path = PROJECT_ROOT / "backend" / "data" / "orders.csv"
    orders = pd.read_csv(orders_path)

    engine = InventoryEngine()

    print("\nTesting Inventory Engine\n")

    for _, order in orders.head(5).iterrows():
        order_dict = order.to_dict()
        result = engine.check_availability(order_dict)

        print("-" * 80)
        print("Order ID:", order_dict["order_id"])
        print("Lens:", order_dict["lens_type"], order_dict["lens_index"], order_dict["coating"])
        print("Required Power:", order_dict["required_power"])
        print("Availability:", result["availability"])
        print("Explanation:", result["explanation"])
        print("Next Step:", result["next_step"])


if __name__ == "__main__":
    main()