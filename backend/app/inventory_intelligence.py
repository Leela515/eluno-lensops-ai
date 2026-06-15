from math import ceil
from pathlib import Path

import joblib
import pandas as pd


POWER_BANDS = {
    "HIGH_MINUS": (-8.0, -4.01),
    "MID_MINUS": (-4.0, -2.01),
    "LOW_MINUS": (-2.0, -0.01),
    "LOW_PLUS": (0.0, 2.0),
    "HIGH_PLUS": (2.01, 5.0),
}


def power_band(power: float) -> str:
    if power < -4:
        return "HIGH_MINUS"
    if power < -2:
        return "MID_MINUS"
    if power < 0:
        return "LOW_MINUS"
    if power <= 2:
        return "LOW_PLUS"
    return "HIGH_PLUS"


class InventoryIntelligence:
    def __init__(self, model_path: Path | None = None) -> None:
        base_dir = Path(__file__).resolve().parent.parent
        self.model_path = model_path or (
            base_dir / "models" / "inventory_demand_model.pkl"
        )
        self.model = joblib.load(self.model_path)

    def predict_order_demand(
        self,
        order: dict,
        local_available_quantity: int,
    ) -> dict:
        requested_power = min(
            float(order.get("left_sphere", order.get("required_power", 0))),
            float(order.get("right_sphere", order.get("required_power", 0))),
        )
        band = power_band(requested_power)
        features = pd.DataFrame(
            [
                {
                    "store_location": order.get("store_location", ""),
                    "lens_type": order.get("lens_type", ""),
                    "lens_index": str(order.get("lens_index", "")),
                    "coating": order.get("coating", ""),
                    "power_band": band,
                }
            ]
        )
        predicted_90_day_orders = max(0.0, float(self.model.predict(features)[0]))
        predicted_30_day_units = predicted_90_day_orders * 2 / 3
        target_stock = max(2, ceil(predicted_30_day_units * 1.25))
        recommended_reorder = max(0, target_stock - int(local_available_quantity))
        days_of_cover = (
            round(local_available_quantity / predicted_30_day_units * 30, 1)
            if predicted_30_day_units > 0.1
            else 999.0
        )

        if local_available_quantity == 0 and predicted_30_day_units >= 2:
            stockout_risk = "HIGH"
        elif days_of_cover < 14:
            stockout_risk = "HIGH"
        elif days_of_cover < 30:
            stockout_risk = "MEDIUM"
        else:
            stockout_risk = "LOW"

        if recommended_reorder > 0:
            recommendation = (
                f"Stock {recommended_reorder} additional units at "
                f"{order.get('store_location', 'this store')}."
            )
        else:
            recommendation = "Current local stock covers forecast demand."

        return {
            "power_band": band,
            "predicted_90_day_orders": round(predicted_90_day_orders, 1),
            "predicted_30_day_units": round(predicted_30_day_units, 1),
            "local_available_quantity": int(local_available_quantity),
            "target_stock_units": target_stock,
            "recommended_reorder_units": recommended_reorder,
            "estimated_days_of_cover": days_of_cover,
            "stockout_risk": stockout_risk,
            "recommendation": recommendation,
            "model_used": (
                "RandomForestRegressor trained on historical demand by store, "
                "lens, coating, index, and power band"
            ),
        }

    def recommend_inventory(self, inventory: list[dict]) -> list[dict]:
        recommendations = []
        for item in inventory:
            overlapping_bands = [
                band
                for band, (minimum, maximum) in POWER_BANDS.items()
                if float(item["max_power"]) >= minimum
                and float(item["min_power"]) <= maximum
            ]
            forecasts = []
            for band in overlapping_bands:
                features = pd.DataFrame(
                    [
                        {
                            "store_location": item["store_location"],
                            "lens_type": item["lens_type"],
                            "lens_index": str(item["lens_index"]),
                            "coating": item["coating"],
                            "power_band": band,
                        }
                    ]
                )
                forecasts.append(max(0.0, float(self.model.predict(features)[0])))

            predicted_30_day_units = sum(forecasts) * 2 / 3
            target_stock = max(
                int(item.get("reorder_level", 0)),
                ceil(predicted_30_day_units * 1.25),
            )
            available = int(item.get("available_quantity", item.get("quantity", 0)))
            reorder = max(0, target_stock - available)
            if reorder <= 0:
                continue
            recommendations.append(
                {
                    "inventory_id": item["inventory_id"],
                    "store_location": item["store_location"],
                    "lens_type": item["lens_type"],
                    "lens_index": str(item["lens_index"]),
                    "coating": item["coating"],
                    "power_range": (
                        f"{item['min_power']} to {item['max_power']}"
                    ),
                    "available_quantity": available,
                    "predicted_30_day_units": round(predicted_30_day_units, 1),
                    "target_stock_units": target_stock,
                    "recommended_reorder_units": reorder,
                    "priority": "HIGH" if available == 0 else "MEDIUM",
                    "model_used": "Historical inventory demand Random Forest",
                }
            )
        return sorted(
            recommendations,
            key=lambda row: (
                row["priority"] == "HIGH",
                row["recommended_reorder_units"],
            ),
            reverse=True,
        )
