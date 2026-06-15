from pathlib import Path
from datetime import datetime, timedelta
import random
import csv


random.seed(42)

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


LENS_TYPES = ["Single Vision", "Progressive", "Bifocal"]
LENS_INDEXES = ["1.56", "1.60", "1.67", "1.74"]
COATINGS = ["Standard", "Anti Glare", "Blue Cut", "Photochromic"]
STORES = ["HSR Layout", "Indiranagar", "Koramangala", "Whitefield"]
SUPPLIERS = ["In-House", "Essilor", "Zeiss", "Local Lab Partner"]

STATUS_FLOW = [
    "Order Created",
    "Inventory Check",
    "Lens Allocation",
    "Lab Processing",
    "Coating",
    "Frame Fitting",
    "Quality Check",
    "Dispatch",
    "Delivered",
]


SLA_BY_LENS_TYPE = {
    "Single Vision": 48,
    "Bifocal": 72,
    "Progressive": 96,
}


def write_csv(filename: str, rows: list[dict]) -> None:
    if not rows:
        return

    file_path = DATA_DIR / filename

    with file_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    print(f"Created {file_path}")


def generate_inventory() -> list[dict]:
    inventory = []
    inventory_id = 1

    for lens_type in LENS_TYPES:
        for lens_index in LENS_INDEXES:
            for coating in COATINGS:
                is_common_lens = (
                    lens_type == "Single Vision"
                    and lens_index in ["1.56", "1.60"]
                    and coating in ["Standard", "Anti Glare", "Blue Cut"]
                )

                is_premium_lens = lens_index in ["1.67", "1.74"] or lens_type == "Progressive"

                quantity = random.randint(60, 180) if is_common_lens else random.randint(0, 35)
                supplier_type = "In-House" if quantity > 0 else "External"
                supplier_name = "In-House" if supplier_type == "In-House" else random.choice(SUPPLIERS[1:])
                lead_time_days = 0 if supplier_type == "In-House" else random.randint(2, 5)

                if is_premium_lens:
                    min_power = random.choice([-8.0, -7.0, -6.0])
                    max_power = random.choice([3.0, 4.0, 5.0])
                else:
                    min_power = random.choice([-4.0, -5.0, -6.0])
                    max_power = random.choice([2.0, 3.0, 4.0])

                inventory.append({
                    "inventory_id": f"INV-{inventory_id:04d}",
                    "lens_type": lens_type,
                    "lens_index": lens_index,
                    "coating": coating,
                    "min_power": min_power,
                    "max_power": max_power,
                    "quantity": quantity,
                    "store_location": random.choice(STORES),
                    "supplier_type": supplier_type,
                    "supplier_name": supplier_name,
                    "lead_time_days": lead_time_days,
                    "reorder_level": 20 if is_common_lens else 8,
                })

                inventory_id += 1

    return inventory


def find_inventory_match(order: dict, inventory: list[dict]) -> dict | None:
    required_power = min(float(order["left_sphere"]), float(order["right_sphere"]))

    for item in inventory:
        same_config = (
            item["lens_type"] == order["lens_type"]
            and item["lens_index"] == order["lens_index"]
            and item["coating"] == order["coating"]
        )

        power_available = item["min_power"] <= required_power <= item["max_power"]

        if same_config and power_available and item["quantity"] > 0:
            return item

    return None


def generate_active_orders(inventory: list[dict], count: int = 120) -> list[dict]:
    orders = []

    for i in range(1, count + 1):
        lens_type = random.choices(
            LENS_TYPES,
            weights=[0.65, 0.25, 0.10],
            k=1
        )[0]

        lens_index = random.choices(
            LENS_INDEXES,
            weights=[0.40, 0.30, 0.20, 0.10],
            k=1
        )[0]

        coating = random.choices(
            COATINGS,
            weights=[0.15, 0.35, 0.35, 0.15],
            k=1
        )[0]

        age_bucket = random.choices(
            ["fresh", "normal", "near_risk", "breached"],
            weights=[0.35, 0.40, 0.18, 0.07],
            k=1
        )[0]

        sla_hours = SLA_BY_LENS_TYPE[lens_type]

        if age_bucket == "fresh":
            order_age_hours = random.randint(2, int(sla_hours * 0.30))
        elif age_bucket == "normal":
            order_age_hours = random.randint(int(sla_hours * 0.30), int(sla_hours * 0.70))
        elif age_bucket == "near_risk":
            order_age_hours = random.randint(int(sla_hours * 0.70), int(sla_hours * 0.95))
        else:
            order_age_hours = random.randint(int(sla_hours * 1.02), int(sla_hours * 1.30))

        created_at = datetime.now() - timedelta(hours=order_age_hours)

        left_sphere = round(random.uniform(-8.0, 4.0) * 4) / 4
        right_sphere = round(random.uniform(-8.0, 4.0) * 4) / 4
        required_power = min(left_sphere, right_sphere)

        order = {
            "order_id": f"EL-{1000 + i}",
            "customer_name": f"Customer {i}",
            "store_location": random.choice(STORES),
            "lens_type": lens_type,
            "lens_index": lens_index,
            "coating": coating,
            "left_sphere": left_sphere,
            "right_sphere": right_sphere,
            "required_power": required_power,
            "current_status": random.choice(STATUS_FLOW[:-1]),
            "order_created_at": created_at.isoformat(timespec="seconds"),
            "sla_hours": SLA_BY_LENS_TYPE[lens_type],
            "inventory_status": "",
            "expected_delivery_at": "",
            "delay_reason": "",
            "qc_failed_count": random.choices([0, 1, 2], weights=[0.82, 0.15, 0.03], k=1)[0],
        }

        match = find_inventory_match(order, inventory)
        order["inventory_status"] = "IN_HOUSE" if match else "EXTERNAL_PROCUREMENT_REQUIRED"

        lead_time_days = 0 if match else random.randint(2, 5)
        order["expected_delivery_at"] = (
            created_at + timedelta(hours=order["sla_hours"], days=lead_time_days)
        ).isoformat(timespec="seconds")

        if order["inventory_status"] == "EXTERNAL_PROCUREMENT_REQUIRED":
            order["delay_reason"] = random.choice([
                "Lens power not available in-house",
                "External supplier lead time",
                "Premium lens index requires procurement",
            ])
        elif order["qc_failed_count"] > 0:
            order["delay_reason"] = "QC failure triggered rework"

        orders.append(order)

    return orders


def generate_status_history(orders: list[dict]) -> list[dict]:
    history = []
    history_id = 1

    for order in orders:
        created_at = datetime.fromisoformat(order["order_created_at"])
        current_status_index = STATUS_FLOW.index(order["current_status"])

        changed_at = created_at

        for status in STATUS_FLOW[: current_status_index + 1]:
            changed_at += timedelta(hours=random.randint(2, 10))

            history.append({
                "history_id": f"HIST-{history_id:05d}",
                "order_id": order["order_id"],
                "status": status,
                "changed_at": changed_at.isoformat(timespec="seconds"),
                "changed_by": random.choice(["Store Staff", "Ops Team", "Lab Team", "System"]),
                "delay_reason": order["delay_reason"] if status == order["current_status"] else "",
                "notes": f"Order moved to {status}",
            })

            history_id += 1

        if int(order["qc_failed_count"]) > 0:
            history.append({
                "history_id": f"HIST-{history_id:05d}",
                "order_id": order["order_id"],
                "status": "Rework Required",
                "changed_at": (changed_at + timedelta(hours=2)).isoformat(timespec="seconds"),
                "changed_by": "QC Team",
                "delay_reason": "QC failure triggered rework",
                "notes": "Lens sent back for rework",
            })

            history_id += 1

    return history


def generate_historical_orders(count: int = 5000) -> list[dict]:
    rows = []

    for i in range(1, count + 1):
        lens_type = random.choices(LENS_TYPES, weights=[0.65, 0.25, 0.10], k=1)[0]
        lens_index = random.choices(LENS_INDEXES, weights=[0.40, 0.30, 0.20, 0.10], k=1)[0]
        coating = random.choices(COATINGS, weights=[0.15, 0.35, 0.35, 0.15], k=1)[0]
        required_power = round(
            max(-8.0, min(5.0, random.gauss(-1.5, 2.25))) * 4
        ) / 4

        inventory_available = random.choices([True, False], weights=[0.72, 0.28], k=1)[0]
        supplier_type = "In-House" if inventory_available else "External"

        sla_hours = SLA_BY_LENS_TYPE[lens_type]

        base_hours = {
            "Single Vision": random.randint(18, 55),
            "Bifocal": random.randint(36, 85),
            "Progressive": random.randint(48, 120),
        }[lens_type]

        if supplier_type == "External":
            base_hours += random.randint(24, 96)

        if lens_index in ["1.67", "1.74"]:
            base_hours += random.randint(8, 30)

        if coating in ["Blue Cut", "Photochromic"]:
            base_hours += random.randint(4, 20)

        qc_failed_count = random.choices([0, 1, 2], weights=[0.85, 0.12, 0.03], k=1)[0]
        base_hours += qc_failed_count * random.randint(12, 36)

        sla_breached = base_hours > sla_hours
        current_status = random.choices(
            STATUS_FLOW[:-1] + ["Rework Required"],
            weights=[0.08, 0.10, 0.12, 0.18, 0.16, 0.14, 0.12, 0.06, 0.04],
            k=1,
        )[0]
        stage_progress = {
            "Order Created": 0.08,
            "Inventory Check": 0.16,
            "Lens Allocation": 0.25,
            "Lab Processing": 0.48,
            "Coating": 0.64,
            "Frame Fitting": 0.75,
            "Quality Check": 0.86,
            "Dispatch": 0.95,
            "Rework Required": 0.62,
        }[current_status]
        elapsed_hours = max(
            1,
            round(base_hours * random.uniform(stage_progress * 0.75, stage_progress), 2),
        )
        remaining_hours = round(sla_hours - elapsed_hours, 2)
        hours_in_current_stage = round(
            random.uniform(1, max(2, elapsed_hours * 0.35)),
            2,
        )
        status_history_count = max(
            1,
            STATUS_FLOW.index(current_status) + 1
            if current_status in STATUS_FLOW
            else 8 + qc_failed_count,
        )

        rows.append({
            "order_id": f"HIST-EL-{i:05d}",
            "store_location": random.choice(STORES),
            "lens_type": lens_type,
            "lens_index": lens_index,
            "coating": coating,
            "required_power": required_power,
            "supplier_type": supplier_type,
            "inventory_available": inventory_available,
            "qc_failed_count": qc_failed_count,
            "current_status": current_status,
            "elapsed_hours": elapsed_hours,
            "remaining_hours": remaining_hours,
            "hours_in_current_stage": hours_in_current_stage,
            "status_history_count": status_history_count,
            "total_processing_hours": base_hours,
            "sla_hours": sla_hours,
            "sla_breached": sla_breached,
        })

    return rows


def main() -> None:
    inventory = generate_inventory()
    orders = generate_active_orders(inventory)
    status_history = generate_status_history(orders)
    historical_orders = generate_historical_orders()

    write_csv("inventory.csv", inventory)
    write_csv("orders.csv", orders)
    write_csv("order_status_history.csv", status_history)
    write_csv("historical_orders.csv", historical_orders)
    reservations_path = DATA_DIR / "inventory_reservations.csv"
    with reservations_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow([
            "reservation_id",
            "order_id",
            "inventory_id",
            "eye",
            "quantity",
            "source_store",
            "destination_store",
            "fulfillment_type",
            "status",
            "reserved_at",
            "consumed_at",
            "released_at",
        ])
    alert_history_path = DATA_DIR / "alert_dispatch_history.csv"
    with alert_history_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow([
            "dispatch_id",
            "order_id",
            "alert_type",
            "severity",
            "dispatched_at",
            "delivery_status",
        ])

    print("\nSynthetic data generation complete.")
    print(f"Inventory rows: {len(inventory)}")
    print(f"Active orders: {len(orders)}")
    print(f"Status history rows: {len(status_history)}")
    print(f"Historical orders: {len(historical_orders)}")


if __name__ == "__main__":
    main()
