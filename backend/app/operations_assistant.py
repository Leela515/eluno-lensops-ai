class OperationsAssistant:
    def assist(self, order: dict) -> dict:
        status = order["current_status"]
        risk = order["predicted_risk_level"]
        probability = float(order.get("breach_probability", 0))
        remaining = float(order.get("remaining_hours", 0))
        stage_hours = float(order.get("hours_in_current_stage", 0))
        fulfillment = order.get("inventory_fulfillment", {})
        demand = fulfillment.get("demand_intelligence", {})
        allowed = order.get("allowed_status_transitions", [])

        actions = []
        rationale = []

        if status in {"Order Created", "Inventory Check"}:
            decision = "Validate fulfillment and protect the SLA before allocation."
            if fulfillment.get("fulfillment_type") == "EXTERNAL_PROCUREMENT":
                actions.append("Create the external procurement request now.")
                rationale.append("A complete in-network lens pair is unavailable.")
            elif fulfillment.get("fulfillment_type") == "INTER_STORE_TRANSFER":
                actions.append("Reserve network stock and initiate the store transfer.")
                rationale.append(
                    f"The transfer adds about "
                    f"{fulfillment.get('transfer_lead_hours', 24)} hours."
                )
            else:
                actions.append("Reserve the local lens pair.")
                rationale.append("The requested pair is available locally.")
            if demand.get("recommended_reorder_units", 0) > 0:
                actions.append(demand["recommendation"])
                rationale.append(
                    "Historical demand indicates local stock may not cover the "
                    "next demand window."
                )
        elif status == "Lens Allocation":
            decision = "Confirm the reserved pair and release it to lab processing."
            actions.append("Verify both eye reservations before starting the lab.")
            rationale.append("Allocation is the final inventory control point.")
        elif status in {"Lab Processing", "Coating", "Frame Fitting"}:
            decision = "Prioritize the current production stage using predicted SLA risk."
            if stage_hours >= 12:
                actions.append("Escalate the stage owner and record the blocking reason.")
                rationale.append(
                    f"The order has remained in {status} for {stage_hours:.1f} hours."
                )
            else:
                actions.append("Confirm the stage owner and expected completion time.")
            if risk in {"HIGH", "CRITICAL"}:
                actions.append("Move the order into the priority production queue.")
                rationale.append(
                    f"The breach model estimates {probability:.0%} risk."
                )
        elif status in {"Quality Check", "Rework Required"}:
            decision = "Reduce rework risk before committing to dispatch."
            if status == "Rework Required":
                actions.append("Confirm replacement inventory and restart lab processing.")
                rationale.append("A previous QC failure has created a rework cycle.")
            else:
                actions.append("Complete QC evidence and choose Dispatch or QC Failed.")
                rationale.append("The next decision determines delivery or rework.")
        elif status == "Dispatch":
            decision = "Protect final-mile delivery against the predicted completion time."
            actions.append("Confirm courier handoff and customer delivery window.")
            rationale.append(
                f"Only {remaining:.1f} SLA hours remain."
            )
        else:
            decision = "No further operational intervention is required."
            actions.append("Close the order and retain the outcome for model retraining.")
            rationale.append("The order is delivered and the workflow is terminal.")

        if risk in {"HIGH", "CRITICAL"} and status not in {"Delivered"}:
            actions.append(order["recommended_action"])

        urgency = (
            "CRITICAL"
            if risk == "CRITICAL"
            else "HIGH"
            if risk == "HIGH" or remaining <= 8
            else "MEDIUM"
            if risk == "MEDIUM" or remaining <= 18
            else "LOW"
        )
        return {
            "decision": decision,
            "urgency": urgency,
            "recommended_next_status": allowed[0] if len(allowed) == 1 else None,
            "actions": list(dict.fromkeys(actions)),
            "rationale": rationale,
            "confidence": round(max(probability, 1 - probability), 2),
            "based_on_models": [
                model
                for model in (
                    order.get("model_used"),
                    order.get("tat_model_used"),
                    demand.get("model_used"),
                )
                if model
            ],
            "guardrail": (
                "AI recommendations are advisory. Workflow validation, inventory "
                "reservation, and required delay reasons remain enforced by the system."
            ),
        }
