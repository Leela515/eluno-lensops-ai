# Architecture Note

## System

The Next.js dashboard calls a FastAPI service. FastAPI coordinates four domain
components: inventory matching, historical demand intelligence, order
lifecycle and audit history, SLA calculation, stage assistance, and ML breach
prediction. CSV files provide a portable prototype data store, while trained
scikit-learn pipelines are stored with `joblib`.

## AI models

A Random Forest regressor predicts total order turnaround time. From this, the
system derives remaining processing hours, predicted completion time, and
expected hours over or under SLA. A separate Random Forest classifier predicts
whether an active order will breach its SLA.

A second Random Forest regressor learns 90-day demand counts across store,
lens type, lens index, coating, and prescription power band. It forecasts
30-day unit demand and derives target stock, days of cover, stockout risk, and
recommended reorder quantity. The inventory planner ranks understocked lens
ranges so operators can decide what should be held in-house.

Demand evaluation splits the raw synthetic order snapshots 80/20 before
aggregation. The model is trained on demand counts from the training partition,
and predictions are scaled to the held-out period before comparison with its
observed counts. Current holdout results are MAE 0.71, RMSE 1.07, and R2 0.584.
After evaluation, the deployment artifact is refit on all available snapshots.

The raw regression output is constrained by a small stage-completion floor so
an unfinished order cannot report zero remaining work after it has already run
longer than the model estimate. The API retains the raw model estimate for
auditability.

Random Forest models were selected because they handle nonlinear interactions
between lens complexity, procurement, workflow stage, elapsed time, and rework
without requiring a large dataset. Preprocessing pipelines one-hot encode
categorical features and pass numeric features to the trees.

The training dataset contains 5,000 synthetic historical order snapshots.
Training and runtime use the same feature names. Runtime features are calculated
from the latest order, inventory match, SLA clock, and status-history records.
Already-breached orders use an explicit deterministic override because their
outcome is known rather than predicted.

The AI output includes predicted TAT and ETA, SLA variance, breach probability,
risk band, demand forecast, stock recommendation, and a stage-specific
intervention plan. The operations assistant is a hybrid decision-support layer:
learned model outputs provide risk, timing, and demand signals, while
traceable business rules convert them into operational actions. It is not
presented as an LLM.

The order explanation endpoint uses a local Ollama model as a generative
presentation layer. It receives only a structured fact packet containing model
outputs, workflow facts, inventory state, and guarded actions. The prompt
forbids invented facts and requires JSON output. The UI displays the generation
source and model name. If Ollama is unavailable or returns invalid output, the
service uses an explicitly labelled deterministic fallback.

## Workflow

1. A lens pair is checked independently against power range, unreserved
   quantity, and destination store.
2. Local stock is preferred; remote stock creates a one-day inter-store
   transfer; otherwise the order uses external procurement.
3. Historical demand intelligence reports whether the requested power band and
   lens combination should be stocked locally.
4. `Lens Allocation` writes an idempotent reservation ledger entry for each
   eye. `Lab Processing` consumes those reservations and decrements on-hand
   stock. QC failure reserves a replacement pair when network stock exists.
   Reservation rows retain on-hand and available quantity snapshots. API
   responses enrich these with current quantities for visible audit evidence.
5. Order and status history determine current-stage duration.
6. The SLA engine calculates elapsed and remaining time.
7. The regression pipeline predicts TAT and completion ETA.
8. The classification pipeline predicts breach probability.
9. The stage assistant proposes the next operational intervention.
10. High-risk and breached orders create dashboard alerts.
11. SMTP can deliver those alerts to the operations team.
12. A QC failure increments rework history and moves the order to
   `Rework Required`.

## AI assistance by stage

- Intake and inventory check: forecast local demand, stockout risk, and the
  preferred local, transfer, or procurement action.
- Lens allocation: verify reservation completeness before lab release.
- Lab, coating, and frame fitting: combine stage time and breach probability to
  recommend escalation or priority processing.
- Quality check and rework: recommend dispatch versus documented rework steps
  while accounting for replacement inventory.
- Dispatch: protect the remaining SLA using predicted completion timing.
- Delivered: retain the outcome for later model retraining.

All recommendations are advisory. The explicit state machine, reservation
checks, terminal delivery rule, and mandatory delay reasons remain enforced
independently of model output.

## Workflow controls

Order statuses use an explicit forward-only state machine:

`Order Created -> Inventory Check -> Lens Allocation -> Lab Processing ->
Coating -> Frame Fitting -> Quality Check -> Dispatch -> Delivered`

`Quality Check -> QC Failed` automatically persists `Rework Required`, which
can return only to `Lab Processing`. Delivered is terminal. Same-status retries
are idempotent. QC/rework events and continued processing after an SLA breach
require a delay reason, which is stored in the status audit history.

## Alert calibration

The dashboard alert feed is capped at 25 ranked actions: 15 critical breached
orders and 10 predicted breaches. Predictive alerts require a probability of at
least 0.92 and either 18 hours or less remaining, or at least 12 predicted
hours over SLA. Alerts are deduplicated by order and type. Successful email
dispatches are recorded in a ledger and suppressed for six hours to prevent
repeat notifications.

## Verification

The standard-library test suite exercises the FastAPI ASGI interface and domain
engines without a separate test server. It covers request validation, creation,
workflow transitions, mandatory reasons, terminal delivery, reservations,
consumption, AI/TAT outputs, demand forecasting, stage assistance, alert
calibration, cooldown, and SMTP outcomes.

## Production evolution

For production, replace CSV writes with PostgreSQL transactions, schedule alert
dispatch through a worker, add authentication and role-based access, and retrain
on real historical outcomes with drift and calibration monitoring.
