class DashboardEngine:
    def build_summary(self, orders: list[dict]) -> dict:
        active_orders = sum(
            1 for order in orders if order["current_status"] != "Delivered"
        )

        in_house_orders = sum(
            1
            for order in orders
            if order["inventory_status"]
            in {"IN_HOUSE", "RESERVED_LOCAL", "CONSUMED"}
        )

        inter_store_transfer_orders = sum(
            1
            for order in orders
            if order["inventory_status"]
            in {
                "INTER_STORE_TRANSFER_REQUIRED",
                "INTER_STORE_TRANSFER_RESERVED",
            }
        )

        external_procurement_orders = sum(
            1
            for order in orders
            if order["inventory_status"] == "EXTERNAL_PROCUREMENT_REQUIRED"
        )

        sla_breaches = sum(
            1
            for order in orders
            if order["sla_breached"] is True
        )

        high_risk_orders = sum(
            1
            for order in orders
            if order["predicted_risk_level"] == "HIGH"
        )

        medium_risk_orders = sum(
            1
            for order in orders
            if order["predicted_risk_level"] == "MEDIUM"
        )

        low_risk_orders = sum(
            1
            for order in orders
            if order["predicted_risk_level"] == "LOW"
        )

        return {
            "active_orders": active_orders,
            "in_house_orders": in_house_orders,
            "inter_store_transfer_orders": inter_store_transfer_orders,
            "external_procurement_orders": external_procurement_orders,
            "sla_breaches": sla_breaches,
            "high_risk_orders": high_risk_orders,
            "medium_risk_orders": medium_risk_orders,
            "low_risk_orders": low_risk_orders,
        }
