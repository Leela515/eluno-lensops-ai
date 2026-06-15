from datetime import datetime
from pathlib import Path

import pandas as pd

from app.inventory_intelligence import InventoryIntelligence


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
RESERVATION_COLUMNS = [
    "reservation_id",
    "order_id",
    "inventory_id",
    "eye",
    "quantity",
    "source_store",
    "destination_store",
    "fulfillment_type",
    "status",
    "on_hand_at_reservation",
    "available_before_reservation",
    "reserved_at",
    "consumed_at",
    "released_at",
]


class InventoryReservationError(RuntimeError):
    pass


class InventoryEngine:
    def __init__(
        self,
        inventory_path: Path | None = None,
        reservations_path: Path | None = None,
        intelligence: InventoryIntelligence | None = None,
    ):
        self.inventory_path = inventory_path or DATA_DIR / "inventory.csv"
        self.reservations_path = (
            reservations_path or DATA_DIR / "inventory_reservations.csv"
        )
        self.intelligence = intelligence or InventoryIntelligence()
        self._ensure_reservation_file()

    def _ensure_reservation_file(self) -> None:
        if not self.reservations_path.exists():
            pd.DataFrame(columns=RESERVATION_COLUMNS).to_csv(
                self.reservations_path,
                index=False,
            )
            return

        reservations = pd.read_csv(self.reservations_path).fillna("")
        changed = False
        for column in RESERVATION_COLUMNS:
            if column not in reservations.columns:
                reservations[column] = ""
                changed = True
        if changed:
            reservations[RESERVATION_COLUMNS].to_csv(
                self.reservations_path,
                index=False,
            )

    def _load_inventory(self) -> pd.DataFrame:
        return pd.read_csv(
            self.inventory_path,
            dtype={
                "inventory_id": str,
                "lens_index": str,
                "coating": str,
                "lens_type": str,
            },
        ).fillna("")

    def _save_inventory(self, inventory: pd.DataFrame) -> None:
        inventory.to_csv(self.inventory_path, index=False)

    def _load_reservations(self) -> pd.DataFrame:
        self._ensure_reservation_file()
        return pd.read_csv(
            self.reservations_path,
            dtype={
                "reservation_id": str,
                "order_id": str,
                "inventory_id": str,
            },
        ).fillna("")

    def _save_reservations(self, reservations: pd.DataFrame) -> None:
        reservations.to_csv(self.reservations_path, index=False)

    def _inventory_with_available_quantity(self) -> pd.DataFrame:
        inventory = self._load_inventory()
        reservations = self._load_reservations()
        active = reservations[reservations["status"] == "RESERVED"].copy()

        if active.empty:
            reserved_by_item: dict[str, int] = {}
        else:
            active["quantity"] = pd.to_numeric(
                active["quantity"],
                errors="coerce",
            ).fillna(0)
            reserved_by_item = (
                active.groupby("inventory_id")["quantity"].sum().astype(int).to_dict()
            )

        inventory["quantity"] = pd.to_numeric(
            inventory["quantity"],
            errors="coerce",
        ).fillna(0).astype(int)
        inventory["reserved_quantity"] = (
            inventory["inventory_id"].map(reserved_by_item).fillna(0).astype(int)
        )
        inventory["available_quantity"] = (
            inventory["quantity"] - inventory["reserved_quantity"]
        ).clip(lower=0)
        return inventory

    def list_inventory(self) -> list[dict]:
        return self._inventory_with_available_quantity().to_dict(
            orient="records"
        )

    def list_reservations(self) -> list[dict]:
        return self._load_reservations().to_dict(orient="records")

    def list_ai_recommendations(self) -> list[dict]:
        return self.intelligence.recommend_inventory(self.list_inventory())

    @staticmethod
    def _find_pair(
        left_candidates: pd.DataFrame,
        right_candidates: pd.DataFrame,
    ) -> tuple[dict, dict] | None:
        if left_candidates.empty or right_candidates.empty:
            return None

        left_candidates = left_candidates.sort_values(
            ["available_quantity", "lead_time_days"],
            ascending=[False, True],
        )
        right_candidates = right_candidates.sort_values(
            ["available_quantity", "lead_time_days"],
            ascending=[False, True],
        )

        for _, left in left_candidates.iterrows():
            for _, right in right_candidates.iterrows():
                same_item = left["inventory_id"] == right["inventory_id"]
                required_quantity = 2 if same_item else 1
                if int(left["available_quantity"]) < required_quantity:
                    continue
                if not same_item and int(right["available_quantity"]) < 1:
                    continue
                return left.to_dict(), right.to_dict()
        return None

    def check_availability(self, order: dict) -> dict:
        inventory = self._inventory_with_available_quantity()
        left_power = float(order.get("left_sphere", order.get("required_power", 0)))
        right_power = float(order.get("right_sphere", order.get("required_power", 0)))
        destination_store = str(order.get("store_location", "")).strip()

        base_filter = (
            (inventory["lens_type"] == order["lens_type"])
            & (inventory["lens_index"].astype(str) == str(order["lens_index"]))
            & (inventory["coating"] == order["coating"])
            & (inventory["available_quantity"] > 0)
        )
        left_candidates = inventory[
            base_filter
            & (inventory["min_power"] <= left_power)
            & (inventory["max_power"] >= left_power)
        ]
        right_candidates = inventory[
            base_filter
            & (inventory["min_power"] <= right_power)
            & (inventory["max_power"] >= right_power)
        ]
        local_candidate_ids = set(
            left_candidates[
                left_candidates["store_location"] == destination_store
            ]["inventory_id"]
        ) | set(
            right_candidates[
                right_candidates["store_location"] == destination_store
            ]["inventory_id"]
        )
        local_available_quantity = int(
            inventory[inventory["inventory_id"].isin(local_candidate_ids)][
                "available_quantity"
            ].sum()
        )
        demand_intelligence = self.intelligence.predict_order_demand(
            order,
            local_available_quantity,
        )

        local_pair = None
        if destination_store:
            local_pair = self._find_pair(
                left_candidates[
                    left_candidates["store_location"] == destination_store
                ],
                right_candidates[
                    right_candidates["store_location"] == destination_store
                ],
            )

        pair = local_pair or self._find_pair(left_candidates, right_candidates)
        if pair:
            left_match, right_match = pair
            source_stores = sorted(
                {
                    str(left_match["store_location"]),
                    str(right_match["store_location"]),
                }
            )
            is_local = bool(
                destination_store
                and all(store == destination_store for store in source_stores)
            )
            fulfillment_type = (
                "LOCAL_STOCK" if is_local else "INTER_STORE_TRANSFER"
            )
            availability = (
                "IN_HOUSE" if is_local else "INTER_STORE_TRANSFER_REQUIRED"
            )
            transfer_lead_hours = 0 if is_local else 24
            explanation = (
                f"Both lenses are available at {destination_store}."
                if is_local
                else (
                    "The lens pair is available within the store network and "
                    f"will transfer from {', '.join(source_stores)} to "
                    f"{destination_store or 'the destination store'}."
                )
            )
            return {
                "availability": availability,
                "fulfillment_type": fulfillment_type,
                "destination_store": destination_store,
                "source_stores": source_stores,
                "transfer_lead_hours": transfer_lead_hours,
                "left_power": left_power,
                "right_power": right_power,
                "left_available": True,
                "right_available": True,
                "matched_inventory": {
                    "left": left_match,
                    "right": right_match,
                },
                "demand_intelligence": demand_intelligence,
                "explanation": explanation,
                "next_step": (
                    "Move order to Lens Allocation"
                    if is_local
                    else "Reserve stock and create an inter-store transfer"
                ),
            }

        return {
            "availability": "EXTERNAL_PROCUREMENT_REQUIRED",
            "fulfillment_type": "EXTERNAL_PROCUREMENT",
            "destination_store": destination_store,
            "source_stores": [],
            "transfer_lead_hours": 0,
            "left_power": left_power,
            "right_power": right_power,
            "left_available": not left_candidates.empty,
            "right_available": not right_candidates.empty,
            "matched_inventory": {
                "left": None,
                "right": None,
            },
            "demand_intelligence": demand_intelligence,
            "explanation": (
                "A complete unreserved lens pair is not available at the order "
                "store or elsewhere in the in-house store network."
            ),
            "next_step": "Create external procurement request",
        }

    def get_order_fulfillment(self, order_id: str) -> dict | None:
        reservations = self._load_reservations()
        order_rows = reservations[reservations["order_id"] == order_id]
        if order_rows.empty:
            return None

        active = order_rows[order_rows["status"] == "RESERVED"]
        relevant = active if not active.empty else order_rows.tail(2)
        inventory = self._inventory_with_available_quantity()
        inventory_by_id = inventory.set_index("inventory_id").to_dict(
            orient="index"
        )
        reservation_evidence = []
        for row in relevant.to_dict(orient="records"):
            item = inventory_by_id.get(str(row["inventory_id"]), {})
            reservation_evidence.append(
                {
                    **row,
                    "on_hand_at_reservation": self._optional_int(
                        row.get("on_hand_at_reservation")
                    ),
                    "available_before_reservation": self._optional_int(
                        row.get("available_before_reservation")
                    ),
                    "current_on_hand_quantity": self._optional_int(
                        item.get("quantity")
                    ),
                    "current_reserved_quantity": self._optional_int(
                        item.get("reserved_quantity")
                    ),
                    "current_available_quantity": self._optional_int(
                        item.get("available_quantity")
                    ),
                }
            )
        return {
            "reservation_status": (
                "RESERVED"
                if not active.empty
                else str(relevant.iloc[-1]["status"])
            ),
            "fulfillment_type": str(relevant.iloc[-1]["fulfillment_type"]),
            "source_stores": sorted(set(relevant["source_store"].astype(str))),
            "destination_store": str(relevant.iloc[-1]["destination_store"]),
            "transfer_lead_hours": (
                24
                if str(relevant.iloc[-1]["fulfillment_type"])
                == "INTER_STORE_TRANSFER"
                else 0
            ),
            "reservations": reservation_evidence,
        }

    @staticmethod
    def _optional_int(value) -> int | None:
        if value in ("", None):
            return None
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None

    def reserve_for_order(self, order: dict) -> dict:
        order_id = str(order["order_id"])
        existing = self.get_order_fulfillment(order_id)
        if existing and existing["reservation_status"] == "RESERVED":
            return existing

        availability = self.check_availability(order)
        if availability["fulfillment_type"] == "EXTERNAL_PROCUREMENT":
            raise InventoryReservationError(
                "A complete in-house lens pair is unavailable; external "
                "procurement is required."
            )

        reservations = self._load_reservations()
        now = datetime.now().isoformat(timespec="seconds")
        next_number = len(reservations) + 1
        rows = []
        for eye in ("left", "right"):
            item = availability["matched_inventory"][eye]
            rows.append(
                {
                    "reservation_id": f"RES-{next_number:06d}",
                    "order_id": order_id,
                    "inventory_id": item["inventory_id"],
                    "eye": eye.upper(),
                    "quantity": 1,
                    "source_store": item["store_location"],
                    "destination_store": order.get("store_location", ""),
                    "fulfillment_type": availability["fulfillment_type"],
                    "status": "RESERVED",
                    "on_hand_at_reservation": int(item["quantity"]),
                    "available_before_reservation": int(
                        item["available_quantity"]
                    ),
                    "reserved_at": now,
                    "consumed_at": "",
                    "released_at": "",
                }
            )
            next_number += 1

        reservations = pd.concat(
            [reservations, pd.DataFrame(rows)],
            ignore_index=True,
        )
        self._save_reservations(reservations)
        result = self.get_order_fulfillment(order_id)
        if result is None:
            raise InventoryReservationError("Reservation could not be persisted.")
        return result

    def consume_for_order(self, order_id: str) -> dict:
        reservations = self._load_reservations()
        active_mask = (
            (reservations["order_id"] == order_id)
            & (reservations["status"] == "RESERVED")
        )
        active = reservations[active_mask].copy()
        if active.empty:
            fulfillment = self.get_order_fulfillment(order_id)
            if fulfillment and fulfillment["reservation_status"] == "CONSUMED":
                return fulfillment
            raise InventoryReservationError(
                "No active lens reservation exists for this order."
            )

        inventory = self._load_inventory()
        active["quantity"] = pd.to_numeric(
            active["quantity"],
            errors="coerce",
        ).fillna(0).astype(int)
        required = active.groupby("inventory_id")["quantity"].sum().to_dict()

        for inventory_id, quantity in required.items():
            matches = inventory.index[
                inventory["inventory_id"] == inventory_id
            ].tolist()
            if not matches:
                raise InventoryReservationError(
                    f"Inventory item {inventory_id} no longer exists."
                )
            idx = matches[0]
            if int(inventory.at[idx, "quantity"]) < int(quantity):
                raise InventoryReservationError(
                    f"Insufficient on-hand stock for {inventory_id}."
                )

        for inventory_id, quantity in required.items():
            idx = inventory.index[
                inventory["inventory_id"] == inventory_id
            ].tolist()[0]
            inventory.at[idx, "quantity"] = (
                int(inventory.at[idx, "quantity"]) - int(quantity)
            )

        now = datetime.now().isoformat(timespec="seconds")
        reservations.loc[active_mask, "status"] = "CONSUMED"
        reservations.loc[active_mask, "consumed_at"] = now
        self._save_inventory(inventory)
        self._save_reservations(reservations)

        result = self.get_order_fulfillment(order_id)
        if result is None:
            raise InventoryReservationError("Consumption could not be persisted.")
        return result

    def release_for_order(self, order_id: str) -> dict | None:
        reservations = self._load_reservations()
        active_mask = (
            (reservations["order_id"] == order_id)
            & (reservations["status"] == "RESERVED")
        )
        if not active_mask.any():
            return self.get_order_fulfillment(order_id)

        reservations.loc[active_mask, "status"] = "RELEASED"
        reservations.loc[
            active_mask,
            "released_at",
        ] = datetime.now().isoformat(timespec="seconds")
        self._save_reservations(reservations)
        return self.get_order_fulfillment(order_id)
