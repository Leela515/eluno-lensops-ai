import os

from fastapi import FastAPI
from fastapi import HTTPException
from pydantic import BaseModel
from typing import Literal
from app.inventory_engine import InventoryEngine, InventoryReservationError
from app.order_engine import OrderEngine, WorkflowValidationError
from app.alert_engine import AlertEngine
from app.dashboard_engine import DashboardEngine
from app.generative_explanation import GenerativeExplanationEngine
from app.config import load_local_env
from fastapi.middleware.cors import CORSMiddleware

load_local_env()

app = FastAPI(title="Eluno LensOps AI")
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

inventory_engine = InventoryEngine()
order_engine = OrderEngine()
alert_engine = AlertEngine()
dashboard_engine = DashboardEngine()
generative_explanation_engine = GenerativeExplanationEngine()


class InventoryCheckRequest(BaseModel):
    lens_type: Literal["Single Vision", "Progressive", "Bifocal"]
    lens_index: Literal["1.56", "1.60", "1.67","1.74"]
    coating: Literal["Standard","Anti Glare","Blue Cut", "Photochromic"]
    left_sphere: float
    right_sphere: float
    required_power: float
    store_location: Literal[
        "HSR Layout",
        "Indiranagar",
        "Koramangala",
        "Whitefield",
    ]

class StatusUpdateRequest(BaseModel):
    new_status: Literal[
        "Order Created",
        "Inventory Check",
        "Lens Allocation",
        "Lab Processing",
        "Coating",
        "Frame Fitting",
        "Quality Check",
        "QC Failed",
        "Rework Required",
        "Dispatch",
        "Delivered",
    ]
    changed_by: str = "Ops Team"
    delay_reason: str = ""
    notes: str = ""

class OrderCreateRequest(BaseModel):
    customer_name: str
    store_location: Literal[
        "HSR Layout",
        "Indiranagar",
        "Koramangala",
        "Whitefield",
    ]
    order_source: Literal["Store", "Website", "WhatsApp", "Partner"]
    frame: str
    lens_type: Literal["Single Vision", "Progressive", "Bifocal"]
    lens_index: Literal["1.56", "1.60", "1.67", "1.74"]
    coating: Literal["Standard", "Anti Glare", "Blue Cut", "Photochromic"]
    left_sphere: float
    right_sphere: float
    created_by: str = "Store Staff"

@app.get("/")
def health_check():
    return{
        "message": "Eluno LensOps AI backend is running",
        "module": "Inventory Management",
    }

@app.post("/inventory/check")
def check_inventory(request: InventoryCheckRequest):
    order = request.model_dump()
    return inventory_engine.check_availability(order)

@app.get("/inventory")
def list_inventory():
    return inventory_engine.list_inventory()

@app.get("/inventory/reservations")
def list_inventory_reservations():
    return inventory_engine.list_reservations()

@app.get("/inventory/ai-recommendations")
def inventory_ai_recommendations():
    return inventory_engine.list_ai_recommendations()

@app.get("/orders")
def list_orders(
    status: str | None = None,
    lens_type: str | None = None,
    store_location: str | None = None,
):
    return order_engine.list_orders(
        status=status,
        lens_type=lens_type,
        store_location=store_location,
    )

@app.post("/orders", status_code=201)
def create_order(request: OrderCreateRequest):
    return order_engine.create_order(request.model_dump())

@app.get("/orders/{order_id}")
def get_order(order_id: str):
    order = order_engine.get_order(order_id)

    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    
    return order

@app.patch("/orders/{order_id}/status")
def update_order_status(order_id: str, request: StatusUpdateRequest):
    try:
        updated_order = order_engine.update_status(
            order_id=order_id,
            new_status=request.new_status,
            changed_by=request.changed_by,
            delay_reason=request.delay_reason,
            notes=request.notes,
        )
    except InventoryReservationError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except WorkflowValidationError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    if updated_order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    
    return updated_order

@app.get("/alerts")
def get_alerts():
    orders = order_engine.list_orders()
    return alert_engine.generate_alerts(orders)

@app.post("/alerts/dispatch")
def dispatch_alerts():
    orders = order_engine.list_orders()
    return alert_engine.dispatch_alerts(orders)

@app.get("/integrations/health")
def integration_health():
    return {
        "ollama": generative_explanation_engine.health(),
        "email": alert_engine.notification_engine.health(),
    }

@app.post("/integrations/email/test")
def test_email_integration():
    result = alert_engine.notification_engine.send_test_email()
    if result["delivery_status"] == "NOT_CONFIGURED":
        raise HTTPException(
            status_code=409,
            detail=(
                "Email is not configured. Set SMTP_HOST, SMTP_PORT, "
                "SMTP_SECURITY, SMTP_USERNAME, SMTP_PASSWORD, "
                "ALERT_FROM_EMAIL, and ALERT_TO_EMAIL."
            ),
        )
    if result["delivery_status"] == "FAILED":
        raise HTTPException(
            status_code=502,
            detail=result.get("delivery_error", "Email delivery failed."),
        )
    return result

@app.get("/dashboard/summary")
def dashboard_summary():

    orders = order_engine.list_orders()

    return dashboard_engine.build_summary(orders)

@app.get("/dashboard/orders")
def dashboard_orders(
    status: str | None = None,
    lens_type: str | None = None,
    store_location: str | None = None,
):
    return order_engine.list_orders(
        status=status,
        lens_type=lens_type,
        store_location=store_location,
    )

@app.get("/dashboard/breaches")
def dashboard_breaches():
    orders = order_engine.list_orders()
    return [
        order for order in orders
        if order["sla_breached"] is True
    ]

@app.get("/dashboard/high-risk")
def dashboard_high_risk():
    orders = order_engine.list_orders()
    return [
        order for order in orders
        if order["predicted_risk_level"] == "HIGH"
    ]

@app.get("/ai/generative-health")
def generative_health():
    return generative_explanation_engine.health()

@app.post("/ai/explain-order/{order_id}")
def explain_order(order_id: str):
    order = order_engine.get_order(order_id)

    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    
    generated = generative_explanation_engine.explain_order(order)

    return {
        "order_id": order["order_id"],
        "ai_summary": generated["executive_summary"],
        "risk_explanation": generated["risk_explanation"],
        "generated_actions": generated["recommended_actions"],
        "watch_signals": generated["watch_signals"],
        "confidence_note": generated["confidence_note"],
        "generation_source": generated["generation_source"],
        "generation_model": generated["generation_model"],
        "fallback_used": generated["fallback_used"],
        "risk_level": order["predicted_risk_level"],
        "recommended_action": order["recommended_action"],
        "model_used": order["model_used"],
        "ai_features": order.get("ai_features", {}),
        "predicted_total_tat_hours": order["predicted_total_tat_hours"],
        "predicted_remaining_tat_hours": order["predicted_remaining_tat_hours"],
        "predicted_completion_at": order["predicted_completion_at"],
        "predicted_sla_variance_hours": order["predicted_sla_variance_hours"],
        "tat_model_used": order["tat_model_used"],
        "operational_assistance": order["operational_assistance"],
    }

@app.get("/ai/assist-order/{order_id}")
def assist_order(order_id: str):
    order = order_engine.get_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return {
        "order_id": order_id,
        "current_status": order["current_status"],
        "risk_level": order["predicted_risk_level"],
        "breach_probability": order["breach_probability"],
        "predicted_completion_at": order["predicted_completion_at"],
        "assistance": order["operational_assistance"],
    }
