from datetime import datetime

class SLAEngine:
    def calculate_sla_status(self, order: dict) -> dict:
        created_at = datetime.fromisoformat(order["order_created_at"])
        now = datetime.now()

        elapsed_hours = round((now - created_at).total_seconds() / 3600, 2)
        sla_hours = float(order["sla_hours"])
        remaining_hours = round(sla_hours - elapsed_hours, 2)

        sla_breached = remaining_hours < 0

        if sla_breached:
            risk_level = "BREACHED"
        elif remaining_hours <= 8:
            risk_level = "HIGH"
        elif remaining_hours <= 18:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        return {
            "elapsed_hours": elapsed_hours,
            "remaining_hours": remaining_hours,
            "sla_breached": sla_breached,
            "risk_level": risk_level,
        }