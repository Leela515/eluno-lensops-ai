from pathlib import Path
from datetime import datetime, timedelta
import pandas as pd
from app.sla_engine import SLAEngine
from app.prediction_engine import PredictionEngine
from app.inventory_engine import InventoryEngine
from app.operations_assistant import OperationsAssistant

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"

ORDERS_PATH = DATA_DIR / "orders.csv"
HISTORY_PATH = DATA_DIR / "order_status_history.csv"
SLA_BY_LENS_TYPE = {
    "Single Vision": 48,
    "Bifocal": 72,
    "Progressive": 96,
}
WORKFLOW_TRANSITIONS = {
    "Order Created": ("Inventory Check",),
    "Inventory Check": ("Lens Allocation",),
    "Lens Allocation": ("Lab Processing",),
    "Lab Processing": ("Coating",),
    "Coating": ("Frame Fitting",),
    "Frame Fitting": ("Quality Check",),
    "Quality Check": ("Dispatch", "QC Failed"),
    "Rework Required": ("Lab Processing",),
    "Dispatch": ("Delivered",),
    "Delivered": (),
}
DELAY_REASON_REQUIRED_STATUSES = {"QC Failed", "Rework Required"}


class WorkflowValidationError(ValueError):
    pass

class OrderEngine:
    def __init__(self):
        self.orders_path = ORDERS_PATH
        self.history_path = HISTORY_PATH
        self.sla_engine = SLAEngine()
        self.prediction_engine = PredictionEngine()
        self.inventory_engine = InventoryEngine()
        self.operations_assistant = OperationsAssistant()

    def _load_orders(self) -> pd.DataFrame:
        return pd.read_csv(
            self.orders_path,
            dtype={
                "order_id": str,
                "lens_index": str,
                "coating": str,
                "lens_type": str,
                "current_status": str,
            }
        ).fillna("")
    
    def _save_orders(self, orders: pd.DataFrame) -> None:
        orders.to_csv(self.orders_path, index=False)

    def _load_history(self) -> pd.DataFrame:
        return pd.read_csv(self.history_path, dtype={"order_id": str}).fillna("")
    
    def _save_history(self, history: pd.DataFrame) -> None:
        history.to_csv(self.history_path, index=False)

    def _reserve_if_network_stock_exists(
        self,
        order: dict,
        force_new_cycle: bool = False,
    ) -> dict | None:
        existing = self.inventory_engine.get_order_fulfillment(order["order_id"])
        if existing and existing["reservation_status"] == "RESERVED":
            return existing
        if (
            existing
            and existing["reservation_status"] == "CONSUMED"
            and not force_new_cycle
        ):
            return existing

        availability = self.inventory_engine.check_availability(order)
        if availability["fulfillment_type"] == "EXTERNAL_PROCUREMENT":
            return None
        return self.inventory_engine.reserve_for_order(order)

    def _add_operational_features(
        self,
        order: dict,
        history: pd.DataFrame,
    ) -> dict:
        order.update(self.sla_engine.calculate_sla_status(order))

        fulfillment = self.inventory_engine.get_order_fulfillment(order["order_id"])
        if fulfillment:
            fulfillment_type = fulfillment["fulfillment_type"]
            reservation_status = fulfillment["reservation_status"]
            if reservation_status == "CONSUMED":
                inventory_status = "CONSUMED"
            elif fulfillment_type == "LOCAL_STOCK":
                inventory_status = "RESERVED_LOCAL"
            else:
                inventory_status = "INTER_STORE_TRANSFER_RESERVED"
            inventory_available = True
            order["inventory_fulfillment"] = fulfillment
            order["transfer_lead_hours"] = fulfillment.get(
                "transfer_lead_hours",
                0,
            )
        else:
            inventory_result = self.inventory_engine.check_availability(order)
            inventory_status = inventory_result["availability"]
            inventory_available = (
                inventory_result["fulfillment_type"] != "EXTERNAL_PROCUREMENT"
            )
            order["inventory_fulfillment"] = inventory_result
            order["transfer_lead_hours"] = inventory_result.get(
                "transfer_lead_hours",
                0,
            )

        order["inventory_status"] = inventory_status
        order["inventory_available"] = inventory_available
        order["supplier_type"] = (
            "In-House"
            if inventory_status in {"IN_HOUSE", "RESERVED_LOCAL", "CONSUMED"}
            else "External"
        )

        order_history = history[history["order_id"] == order["order_id"]].copy()
        order["status_history_count"] = len(order_history)

        if order_history.empty:
            stage_started_at = datetime.fromisoformat(order["order_created_at"])
        else:
            order_history["changed_at_parsed"] = pd.to_datetime(
                order_history["changed_at"],
                errors="coerce",
            )
            current_stage_rows = order_history[
                order_history["status"] == order["current_status"]
            ].dropna(subset=["changed_at_parsed"])
            source_rows = (
                current_stage_rows
                if not current_stage_rows.empty
                else order_history.dropna(subset=["changed_at_parsed"])
            )
            if source_rows.empty:
                stage_started_at = datetime.fromisoformat(order["order_created_at"])
            else:
                stage_started_at = source_rows["changed_at_parsed"].max().to_pydatetime()

        order["hours_in_current_stage"] = max(
            0,
            round((datetime.now() - stage_started_at).total_seconds() / 3600, 2),
        )
        allowed_status_transitions = list(
            WORKFLOW_TRANSITIONS.get(order["current_status"], ())
        )
        required_reasons = set(DELAY_REASON_REQUIRED_STATUSES)
        if order["sla_breached"]:
            required_reasons.update(
                status
                for status in allowed_status_transitions
                if status != "Delivered"
            )
        order["allowed_status_transitions"] = allowed_status_transitions
        order["delay_reason_required_for"] = sorted(required_reasons)
        order.update(self.prediction_engine.predict_breach_risk(order))
        order["operational_assistance"] = self.operations_assistant.assist(order)
        return order

    def list_orders(
            self,
            status: str | None = None,
            lens_type: str | None = None,
            store_location: str | None = None,
        ) -> list[dict]:
            orders = self._load_orders()

            if status:
                 orders = orders[orders["current_status"] == status]
            
            if lens_type:
                 orders = orders[orders["lens_type"] == lens_type]

            if store_location:
                 orders = orders[orders["store_location"] == store_location]

            order_records = orders.to_dict(orient="records")
            history = self._load_history()

            for order in order_records:
                self._add_operational_features(order, history)
            
            return order_records
    
    def get_order(self, order_id: str) -> dict | None:
        orders = self._load_orders()
        matches = orders[orders["order_id"] == order_id]

        if matches.empty:
            return None
         
        history = self._load_history()
        order = matches.iloc[0].to_dict()
        self._add_operational_features(order, history)
        order_history = history[history["order_id"] == order_id]

        order["status_history"] = order_history.to_dict(orient="records")

        return order

    def create_order(self, order_data: dict) -> dict:
        orders = self._load_orders()
        history = self._load_history()
        now = datetime.now()

        numeric_ids = (
            orders["order_id"]
            .str.extract(r"EL-(\d+)", expand=False)
            .dropna()
            .astype(int)
        )
        next_id = int(numeric_ids.max()) + 1 if not numeric_ids.empty else 1001
        order_id = f"EL-{next_id}"
        sla_hours = SLA_BY_LENS_TYPE[order_data["lens_type"]]

        new_order = {
            "order_id": order_id,
            "customer_name": order_data["customer_name"],
            "store_location": order_data["store_location"],
            "order_source": order_data["order_source"],
            "frame": order_data["frame"],
            "lens_type": order_data["lens_type"],
            "lens_index": order_data["lens_index"],
            "coating": order_data["coating"],
            "left_sphere": order_data["left_sphere"],
            "right_sphere": order_data["right_sphere"],
            "required_power": min(
                float(order_data["left_sphere"]),
                float(order_data["right_sphere"]),
            ),
            "current_status": "Order Created",
            "order_created_at": now.isoformat(timespec="seconds"),
            "sla_hours": sla_hours,
            "inventory_status": "",
            "expected_delivery_at": (
                now + timedelta(hours=sla_hours)
            ).isoformat(timespec="seconds"),
            "delay_reason": "",
            "qc_failed_count": 0,
        }

        for column in new_order:
            if column not in orders.columns:
                orders[column] = ""

        orders = pd.concat(
            [orders, pd.DataFrame([new_order], columns=orders.columns)],
            ignore_index=True,
        )
        self._save_orders(orders)

        history_row = {
            "history_id": f"HIST-{len(history) + 1:05d}",
            "order_id": order_id,
            "status": "Order Created",
            "changed_at": now.isoformat(timespec="seconds"),
            "changed_by": order_data.get("created_by", "Store Staff"),
            "delay_reason": "",
            "notes": "Order intake completed.",
        }
        history = pd.concat(
            [history, pd.DataFrame([history_row])],
            ignore_index=True,
        )
        self._save_history(history)

        created_order = self.get_order(order_id)
        if created_order is None:
            raise RuntimeError("Created order could not be loaded")
        return created_order
    
    def update_status(
        self,
        order_id: str,
        new_status: str,
        changed_by: str,
        delay_reason: str = "",
        notes: str = "",
    ) -> dict | None:
        orders = self._load_orders()
        order_index = orders.index[orders["order_id"] == order_id].tolist()

        if not order_index:
            return None

        idx = order_index[0]
        order_record = orders.iloc[idx].to_dict()
        current_status = str(order_record["current_status"])
        allowed_transitions = WORKFLOW_TRANSITIONS.get(current_status)
        if allowed_transitions is None:
            raise WorkflowValidationError(
                f"Current status '{current_status}' is not part of the workflow."
            )
        if new_status == current_status:
            return self.get_order(order_id)
        if new_status not in allowed_transitions:
            allowed_text = ", ".join(allowed_transitions) or "none"
            raise WorkflowValidationError(
                f"Cannot move order from '{current_status}' to '{new_status}'. "
                f"Allowed next status: {allowed_text}."
            )

        sla_status = self.sla_engine.calculate_sla_status(order_record)
        reason_required = (
            new_status in DELAY_REASON_REQUIRED_STATUSES
            or (
                sla_status["sla_breached"]
                and new_status != "Delivered"
            )
        )
        if reason_required and not delay_reason.strip():
            raise WorkflowValidationError(
                "A delay reason is required for this transition."
            )

        persisted_status = new_status
        if new_status == "Lens Allocation":
            self._reserve_if_network_stock_exists(order_record)
        elif new_status == "Lab Processing":
            fulfillment = self.inventory_engine.get_order_fulfillment(order_id)
            if not fulfillment or fulfillment["reservation_status"] != "RESERVED":
                fulfillment = self._reserve_if_network_stock_exists(order_record)
            if fulfillment and fulfillment["reservation_status"] == "RESERVED":
                self.inventory_engine.consume_for_order(order_id)

        if new_status == "QC Failed":
            current_qc_count = int(orders.at[idx, "qc_failed_count"] or 0)
            orders.at[idx, "qc_failed_count"] = current_qc_count + 1

            persisted_status = "Rework Required"
            self._reserve_if_network_stock_exists(
                order_record,
                force_new_cycle=True,
            )

            if not delay_reason:
                delay_reason = "Quality check failed. Order moved into rework loop."

            notes = notes or "QC failure triggered lens rework/reorder workflow."

        if new_status == "Delivered":
            fulfillment = self.inventory_engine.get_order_fulfillment(order_id)
            if fulfillment and fulfillment["reservation_status"] == "RESERVED":
                self.inventory_engine.consume_for_order(order_id)

        orders.at[idx, "current_status"] = persisted_status

        if delay_reason:
            orders.at[idx, "delay_reason"] = delay_reason

        self._save_orders(orders)

        history = self._load_history()

        new_history_row = {
            "history_id": f"HIST-{len(history) + 1:05d}",
            "order_id": order_id,
            "status": new_status,
            "changed_at": datetime.now().isoformat(timespec="seconds"),
            "changed_by": changed_by,
            "delay_reason": delay_reason,
            "notes": notes or f"Order moved to {new_status}",
        }

        history = pd.concat(
            [history, pd.DataFrame([new_history_row])],
            ignore_index=True,
        )

        if new_status == "QC Failed":
            rework_history_row = {
                "history_id": f"HIST-{len(history) + 1:05d}",
                "order_id": order_id,
                "status": "Rework Required",
                "changed_at": datetime.now().isoformat(timespec="seconds"),
                "changed_by": "System",
                "delay_reason": delay_reason,
                "notes": "Automated transition after QC failure.",
            }
            history = pd.concat(
                [history, pd.DataFrame([rework_history_row])],
                ignore_index=True,
            )

        self._save_history(history)

        return self.get_order(order_id)
