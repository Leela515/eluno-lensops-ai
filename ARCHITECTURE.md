# Eluno LensOps AI - Architecture Note

## Solution Overview

Eluno LensOps AI is an integrated order-management system for prescription
eyewear. It supports the complete lifecycle from order intake to delivery,
including lens availability, inventory allocation, production tracking, SLA
monitoring, QC rework and proactive breach alerts.

The **Next.js/TypeScript** dashboard communicates with a **FastAPI** backend
through REST APIs. FastAPI coordinates workflow validation, inventory, SLA
calculations, ML inference, generative explanations and alerts. Prototype data
is stored in CSV files, and trained scikit-learn pipelines are persisted with
`joblib`.

```text
Next.js Dashboard
        |
        v
FastAPI REST API
        |
        +-- Order workflow and audit history
        +-- Inventory matching and reservation
        +-- SLA and alert engine
        +-- scikit-learn prediction models
        +-- Ollama generative AI API
        +-- SMTP email integration
```

## AI Models and APIs Used

| AI model or API | Purpose | Why it was selected |
| --- | --- | --- |
| **Random Forest Regressor - TAT** | Predicts total turnaround time, remaining work and completion ETA. | TAT depends on nonlinear relationships between lens complexity, inventory source, workflow stage, elapsed time and rework. Random Forest performs well on mixed tabular data without requiring a large deep-learning dataset. |
| **Random Forest Classifier - SLA risk** | Produces the probability that an active order will breach its SLA. | A probability score allows the dashboard and alert engine to rank interventions by urgency instead of returning only a binary result. |
| **Random Forest Regressor - demand** | Forecasts demand by store, lens type, index, coating and prescription power band; this drives stockout risk and reorder recommendations. | It captures store-specific nonlinear demand patterns and is practical for the available structured historical data. |
| **Ollama API with Gemma 3 (`gemma3:4b`)** | Generates a concise explanation of order risk and recommended actions. | Local inference keeps order data within the application environment, avoids a paid external AI dependency and is suitable for a portable demonstration. |

The three predictive models are implemented as **scikit-learn pipelines**.
Categorical features are one-hot encoded and numerical features are passed to
the estimators. Training and inference use the same feature schema.

The backend calls Ollama through `GET /api/tags` for health checks and
`POST /api/generate` for explanations. It sends only verified workflow,
inventory, SLA and prediction facts. The prompt requires structured JSON and
forbids invented facts. Invalid or unavailable model responses use a clearly
labelled deterministic fallback.

## Operational Flow

1. Order intake captures the store, source, frame, lens specification and
   left/right prescription.
2. Inventory is checked for each eye. Local stock is preferred, followed by an
   inter-store transfer and then external procurement.
3. The demand model estimates future need and recommends stock levels.
4. Orders follow a validated lifecycle from `Order Created` to `Delivered`.
   Lens Allocation reserves stock; Lab Processing consumes it.
5. TAT and breach predictions are recalculated from the latest workflow state.
6. High-risk orders appear in Risk Pulse and can trigger SMTP email alerts.
7. QC failure requires a reason and moves the order into controlled rework.

## Reliability and Responsible AI

AI supports prediction, prioritization and explanation, but does not control
critical transactions. Deterministic backend rules enforce workflow
transitions, reservations, stock consumption, delay reasons and the terminal
Delivered state. AI therefore cannot skip stages or invent inventory.

Status changes are audited. The API exposes model names, prediction values,
operational features and the generative source for traceability. Calibrated
alert thresholds and a six-hour cooldown reduce notification fatigue.

## Prototype Limitations and Production Evolution

The models use 5,000 synthetic historical snapshots because production data
was not provided; their outputs demonstrate the ML workflow but are not
production-calibrated. A production version would use real completed-order
outcomes, PostgreSQL transactions, background workers, authentication,
role-based access, model-drift monitoring and scheduled retraining.
