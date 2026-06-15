import json
import os
from urllib import error, request


class GenerativeExplanationEngine:
    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        self.base_url = (
            base_url or os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        ).rstrip("/")
        self.model = model or os.getenv("OLLAMA_MODEL", "gemma3:4b")
        self.api_key = os.getenv("OLLAMA_API_KEY", "")
        self.timeout_seconds = timeout_seconds or float(
            os.getenv("OLLAMA_TIMEOUT_SECONDS", "120")
        )

    def health(self) -> dict:
        try:
            response = self._request("GET", "/api/tags")
            available = [
                model.get("name", "")
                for model in response.get("models", [])
            ]
            return {
                "configured": True,
                "available": any(
                    name == self.model or name.startswith(f"{self.model}:")
                    for name in available
                ),
                "model": self.model,
                "available_models": available,
                "provider": "Ollama",
            }
        except (OSError, ValueError, error.URLError) as exc:
            return {
                "configured": True,
                "available": False,
                "model": self.model,
                "available_models": [],
                "provider": "Ollama",
                "error": str(exc),
            }

    def explain_order(self, order: dict) -> dict:
        facts = self._facts(order)
        prompt = (
            "You are an eyewear operations decision-support assistant. "
            "Explain this order using only the JSON facts below. Do not invent "
            "customer details, causes, inventory, dates, or actions. Distinguish "
            "model predictions from known workflow facts. Return strict JSON with "
            "these keys: executive_summary (string), risk_explanation (string), "
            "recommended_actions (array of 2 to 4 short strings), watch_signals "
            "(array of 1 to 3 short strings), and confidence_note (string). "
            "Keep the total response under 220 words. Never claim the prediction "
            "is highly reliable, certain, or causal. The confidence_note must say "
            "that the ML models were trained on synthetic demonstration data and "
            "that a human operator should validate the recommendation.\n\n"
            f"ORDER_FACTS:\n{json.dumps(facts, ensure_ascii=True)}"
        )
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.2,
                "num_predict": 420,
            },
        }

        try:
            response = self._request("POST", "/api/generate", payload)
            generated = json.loads(response["response"])
            self._validate_generated(generated)
            return {
                **generated,
                "generation_source": "OLLAMA",
                "generation_model": response.get("model", self.model),
                "grounded_facts": facts,
                "fallback_used": False,
            }
        except (
            KeyError,
            TypeError,
            ValueError,
            OSError,
            error.URLError,
        ) as exc:
            return self._fallback(order, facts, str(exc))

    def _request(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
    ) -> dict:
        body = (
            json.dumps(payload).encode("utf-8")
            if payload is not None
            else None
        )
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        http_request = request.Request(
            f"{self.base_url}{path}",
            data=body,
            method=method,
            headers=headers,
        )
        with request.urlopen(
            http_request,
            timeout=self.timeout_seconds,
        ) as response:
            return json.loads(response.read().decode("utf-8"))

    @staticmethod
    def _validate_generated(generated: dict) -> None:
        required_strings = (
            "executive_summary",
            "risk_explanation",
            "confidence_note",
        )
        for field in required_strings:
            if not isinstance(generated.get(field), str):
                raise ValueError(f"Ollama response is missing {field}.")
        for field in ("recommended_actions", "watch_signals"):
            if not isinstance(generated.get(field), list):
                raise ValueError(f"Ollama response is missing {field}.")

    @staticmethod
    def _facts(order: dict) -> dict:
        fulfillment = order.get("inventory_fulfillment", {})
        demand = fulfillment.get("demand_intelligence", {})
        assistance = order.get("operational_assistance", {})
        return {
            "order_id": order.get("order_id"),
            "store": order.get("store_location"),
            "lens": {
                "type": order.get("lens_type"),
                "index": order.get("lens_index"),
                "coating": order.get("coating"),
            },
            "current_status": order.get("current_status"),
            "allowed_next_statuses": order.get("allowed_status_transitions", []),
            "sla": {
                "remaining_hours": order.get("remaining_hours"),
                "already_breached": order.get("sla_breached"),
            },
            "predictions": {
                "breach_probability": order.get("breach_probability"),
                "risk_level": order.get("predicted_risk_level"),
                "predicted_total_tat_hours": order.get(
                    "predicted_total_tat_hours"
                ),
                "predicted_remaining_tat_hours": order.get(
                    "predicted_remaining_tat_hours"
                ),
                "predicted_completion_at": order.get(
                    "predicted_completion_at"
                ),
                "predicted_sla_variance_hours": order.get(
                    "predicted_sla_variance_hours"
                ),
            },
            "operations": {
                "hours_in_current_stage": order.get("hours_in_current_stage"),
                "qc_failed_count": order.get("qc_failed_count"),
                "fulfillment_type": fulfillment.get("fulfillment_type"),
                "reservation_status": fulfillment.get("reservation_status"),
                "source_stores": fulfillment.get("source_stores", []),
                "transfer_lead_hours": fulfillment.get(
                    "transfer_lead_hours", 0
                ),
            },
            "demand_forecast": {
                "stockout_risk": demand.get("stockout_risk"),
                "predicted_30_day_units": demand.get(
                    "predicted_30_day_units"
                ),
                "recommended_reorder_units": demand.get(
                    "recommended_reorder_units"
                ),
            },
            "model_signals": {
                "traceable_reason": order.get("prediction_reason"),
                "guarded_actions": assistance.get("actions", []),
            },
            "model_limitations": {
                "training_data": "synthetic demonstration order snapshots",
                "recommendations_are_advisory": True,
            },
        }

    def _fallback(self, order: dict, facts: dict, failure: str) -> dict:
        assistance = order.get("operational_assistance", {})
        return {
            "executive_summary": (
                f"Order {order['order_id']} is in {order['current_status']} "
                f"with {order['predicted_risk_level']} predicted SLA risk."
            ),
            "risk_explanation": order.get(
                "prediction_reason",
                "No traceable risk explanation is available.",
            ),
            "recommended_actions": assistance.get(
                "actions",
                [order.get("recommended_action", "Review this order.")],
            )[:4],
            "watch_signals": assistance.get("rationale", [])[:3],
            "confidence_note": (
                "Deterministic fallback shown because the local generative "
                "model was unavailable."
            ),
            "generation_source": "DETERMINISTIC_FALLBACK",
            "generation_model": self.model,
            "grounded_facts": facts,
            "fallback_used": True,
            "generation_error": failure,
        }
