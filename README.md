# Eluno LensOps AI

An ML-powered order management system for eyewear operations. It manages lens
availability, order stages, SLA tracking, QC rework, TAT prediction, breach
prediction, and operational alerts in one dashboard.

Inventory is store-aware. Lens allocation reserves a left/right pair against
available stock, remote stock creates an inter-store transfer, and lab
processing consumes the reserved quantity. The reservation ledger prevents
multiple orders from claiming the same units.

Order status changes follow a forward-only workflow. The API rejects skipped,
backward, unknown, and post-delivery transitions. QC failures and continued
processing of already-breached orders require an operational delay reason.

## AI capability

The system trains three models on 5,000 historical order snapshots:

- a `RandomForestRegressor` predicts total turnaround time and completion ETA
- a `RandomForestClassifier` predicts SLA breach probability
- a `RandomForestRegressor` forecasts store-level demand by lens type, index,
  coating, and power band

Their inputs include:

- current order stage
- elapsed and remaining SLA hours
- time spent in the current stage
- status-history count and QC failures
- inventory and supplier status
- lens type, index, coating, store, and SLA
- historical store demand and prescription power band

The API returns predicted total TAT, remaining processing time, completion ETA,
SLA variance, breach probability, risk level, explanation, recommended action,
model names, and the live operational features used for inference.

The AI inventory planner converts demand forecasts into target stock, days of
cover, stockout risk, and reorder quantities. A stage-aware operations
assistant combines TAT, breach, inventory-demand, fulfillment, and workflow
signals into advisory actions for intake, allocation, production, QC, rework,
dispatch, and delivery. Workflow rules remain deterministic guardrails.

The demand model is evaluated on a held-out 20% of raw historical snapshots
before the deployment artifact is refit on the complete dataset. The current
synthetic-data holdout reports MAE `0.71`, RMSE `1.07`, and R2 `0.584` across
store/lens/index/coating/power-band demand segments.

Order explanations are generated locally through Ollama. The backend sends a
grounded JSON fact packet to the configured model and requests a structured
operations brief. The response identifies its provider and model in the UI.
If Ollama is unavailable, the API explicitly labels the deterministic fallback
instead of presenting it as generated AI.

## Run locally

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python backend\train_model.py
uvicorn app.main:app --app-dir backend --reload
```

In a second terminal:

```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000`.

Start Ollama before generating an order brief:

```powershell
ollama serve
ollama pull gemma3:4b
```

The default model and endpoint are configurable with `OLLAMA_MODEL` and
`OLLAMA_BASE_URL`. `backend/.env` is loaded automatically for local
development. Deployment environment variables take precedence over that file.

Check both integrations:

```text
GET /integrations/health
```

For deployment, the FastAPI server must be able to reach Ollama. The simplest
options are:

- run FastAPI and Ollama on the same VM and keep
  `OLLAMA_BASE_URL=http://127.0.0.1:11434`
- run Ollama on a separate protected host and set `OLLAMA_BASE_URL` plus the
  optional `OLLAMA_API_KEY`

A serverless backend usually cannot run a multi-gigabyte Ollama model locally.

## Demo

The presentation uses the normal product workflow, not a special demo mode.
Create an order through **New order intake**, or open an existing high-risk
order from the command queue. Use the order panel to generate an Ollama brief
and advance through the legal workflow. See `DEMO_RUNBOOK.md` for the suggested
sequence.

## Alerts

`GET /alerts` previews alerts. `POST /alerts/dispatch` sends them through SMTP
when the variables in `backend/.env.example` are configured. Without SMTP
credentials, alerts correctly report `NOT_CONFIGURED` instead of pretending
they were delivered.

The alert feed is an actionable ranked queue rather than every risky order:
up to 15 breached orders and 10 predictive risks. Predictive alerts require at
least 92% breach probability plus an urgent SLA window or material predicted
SLA overrun. Email dispatch uses a six-hour per-order cooldown.

Configure email in `backend/.env` locally or as deployment environment
variables. For Gmail:

```text
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=your-address@gmail.com
SMTP_PASSWORD=your-16-character-app-password
ALERT_FROM_EMAIL=your-address@gmail.com
ALERT_TO_EMAIL=the-demo-recipient@example.com
```

Gmail requires two-step verification and an app password. Do not use your
normal account password.

For Outlook or Microsoft 365:

```text
SMTP_HOST=smtp.office365.com
SMTP_PORT=587
SMTP_SECURITY=starttls
```

After configuration, restart FastAPI and select **Test email** in the Risk
Pulse panel, or call:

```text
POST /integrations/email/test
```

The health endpoint masks sender and recipient addresses and never returns the
SMTP password.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
cd frontend
npm run lint
```

The backend suite covers FastAPI request validation, order creation, workflow
rules, delay reasons, inventory reservation and consumption, ML response
fields, demand recommendations, stage assistance, alert ranking and cooldown,
and SMTP success/failure behavior.

The order panel displays the full status audit timeline and reservation
evidence, including available and on-hand quantities before reservation and
their current values.

## Deployment

Set `NEXT_PUBLIC_API_URL` to the deployed FastAPI URL and set
`ALLOWED_ORIGINS` to the deployed frontend URL. The backend start command is:

```text
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the assignment architecture note.
