# Eluno LensOps AI Recording Runbook

Target duration: 10 to 12 minutes.

Use the text under **Say** as the spoken script. Instructions under **Action**
are not spoken.

## Recording Setup

Before recording:

- Start the FastAPI backend and Next.js frontend.
- Start Ollama with `gemma3:4b`.
- Open `http://localhost:3000`.
- Confirm the dashboard loads without an error banner.
- Confirm the header shows `Ollama / gemma3:4b`.
- If demonstrating email, confirm the masked recipient appears in the header.
- Open one Risk Pulse order once and confirm that **Generate brief** works.
- Return to the top of the dashboard before starting the recording.

Warm up Ollama:

```powershell
ollama run gemma3:4b "Reply with: ready"
```

Use these values for the new order:

| Field | Value |
| --- | --- |
| Customer | `Aarav Sharma` |
| Frame | `Ray-Ban RX5228` |
| Destination store | `Koramangala` |
| Order source | `Store` |
| Lens type | `Single Vision` |
| Index | `1.56` |
| Coating | `Standard` |
| Left sphere | `-2.50` |
| Right sphere | `-2.50` |

This combination is intended to demonstrate local stock, reservation and
consumption.

## 1. Introduction

**Action:** Start at the top of the dashboard.

**Say:**

> Hello. I am presenting Eluno LensOps AI, an AI-assisted eyewear order
> operations platform that I built.
>
> I designed this system to manage the complete lifecycle of a prescription
> eyewear order, from order intake and lens allocation to production, quality
> control, dispatch and delivery.
>
> My goal was to give operations teams one place to manage inventory, monitor
> turnaround time, identify possible SLA breaches and take action before an
> order is delayed.
>
> I built the frontend with Next.js and TypeScript, and the backend with
> FastAPI. The system combines machine-learning predictions, local generative
> AI through Ollama, inventory controls and a validated order workflow.

## 2. Dashboard Overview

**Action:** Point to the hero area and the six summary cards.

**Say:**

> This is my main operations dashboard.
>
> At the top, I can see the total number of live orders. The summary cards show
> active orders, SLA breaches, high-risk orders, local fulfillment,
> inter-store transfers and orders that require external procurement.
>
> This gives me an immediate view of operational performance across all four
> stores.

**Action:** Scroll slightly and point to **Order command queue**.

**Say:**

> This is the live order command queue.
>
> For every order, I can see the lens specification, current production stage,
> fulfillment method, remaining SLA time and AI-predicted breach risk.
>
> I can also filter this queue by workflow stage, lens type or store. This
> allows me to focus on a specific operational problem without reviewing every
> order individually.

**Action:** Point to **Risk pulse**.

**Say:**

> On the right, I have the Risk Pulse.
>
> I designed this as a prioritized intervention queue rather than a list of
> every order. It ranks urgent orders using breach probability, remaining SLA
> time and predicted SLA overrun.
>
> This helps me focus first on the orders where intervention can have the
> greatest impact.

## 3. Order Intelligence and Generative AI

**Action:** Open the first order in **Risk pulse**.

**Say:**

> I will open a high-risk order to inspect its operational intelligence.
>
> Here I can see its current stage, breach probability, remaining SLA,
> predicted turnaround time and time already spent in the current stage.
>
> I use a Random Forest regression model to predict total turnaround time and a
> separate Random Forest classification model to predict SLA breach
> probability.
>
> These models use live operational features, including lens type, lens index,
> coating, store, inventory status, current workflow stage, elapsed time,
> stage duration and previous quality-control failures.

**Action:** Point to the recommendation and operational assistance sections.

**Say:**

> I also provide a recommended action and stage-specific operational
> assistance.
>
> The recommendations are advisory. My deterministic workflow and inventory
> rules remain in control, so the AI cannot skip a required stage or allocate
> stock that is not available.

**Action:** Click **Generate brief**.

**Say while it loads:**

> I can generate a natural-language operations brief using Ollama and the local
> Gemma 3 model.
>
> I do not send an unrestricted prompt to the model. My backend supplies a
> structured packet of verified order facts, prediction results, inventory
> evidence and permitted workflow actions.

**Action:** Point to the generated explanation and its source label.

**Say:**

> The result explains why this order needs attention and gives the operations
> team practical next steps.
>
> I also display the provider and model used to generate the response. If
> Ollama is unavailable, I clearly label the output as a deterministic
> fallback instead of presenting it as generated AI.

**Action:** Close the order panel.

## 4. Lens Availability Analysis

**Action:** Scroll to **Lens availability lab** and enter:

- Lens type: `Single Vision`
- Index: `1.56`
- Coating: `Standard`
- Left sphere: `-2.50`
- Right sphere: `-2.50`

**Action:** Click **Run availability analysis**.

**Say:**

> Before creating an order, I can analyze lens availability for both eyes.
>
> My inventory engine checks each prescription power against the selected lens
> type, index, coating and supported power range.
>
> It first searches the destination store. If a complete pair is not available
> locally, it searches the other stores for an inter-store transfer. If the
> pair is unavailable across the network, it recommends external procurement.

**Action:** Point to the availability result and forecast values.

**Say:**

> The result shows the fulfillment method and the recommended next step.
>
> I also use a third Random Forest model to forecast demand for this store,
> lens combination and prescription power band.
>
> From that forecast, I calculate expected 30-day demand, stockout risk,
> estimated days of cover and a recommended reorder quantity. This helps the
> business decide which lenses should be maintained in-house.

**Action:** Point briefly to **AI inventory planning** below.

**Say:**

> The AI inventory planning section ranks the combinations most likely to
> become understocked, so purchasing teams can act before a stockout affects
> customer orders.

## 5. New Order Intake

**Action:** In **New order intake**, enter:

- Customer: `Aarav Sharma`
- Frame: `Ray-Ban RX5228`
- Destination store: `Koramangala`
- Order source: `Store`

Keep the lens values from the previous section.

**Say:**

> I will now create a new customer order and demonstrate its controlled
> lifecycle.
>
> I enter the customer name, the selected frame model, the destination store
> and the order source. The lens specification and prescription come from the
> availability section.
>
> In this example, Ray-Ban RX5228 is the frame model. It is separate from Frame
> Fitting, which is a later production stage.

**Action:** Click **Create and score order**.

**Say:**

> As soon as I create the order, my system starts the SLA clock, checks
> inventory, predicts turnaround time and calculates breach risk.
>
> The order starts in the Order Created stage. The workflow engine exposes only
> the next legal transition.

## 6. Reservation and Consumption

The newly created order panel opens automatically.

**Action:** Under **Advance order status**, move from `Order Created` to
`Inventory Check`.

**Say:**

> I will now advance the order to Inventory Check.
>
> Every transition is validated by the backend and recorded in the order
> history with its timestamp and operator.

**Action:** Move from `Inventory Check` to `Lens Allocation`.

**Say:**

> At Lens Allocation, my system reserves one lens for each eye.
>
> A reservation reduces the available quantity without immediately reducing
> the physical on-hand quantity. This prevents two orders from claiming the
> same stock.

**Action:** Point to **Reservation and consumption evidence**.

**Say:**

> I can now see the reservation evidence for this order, including the
> quantities before reservation and the quantities currently available.

**Action:** Move from `Lens Allocation` to `Lab Processing`.

**Say:**

> When I begin Lab Processing, the reservation is consumed and the physical
> on-hand quantity is reduced.
>
> This separates allocation from actual consumption and gives me an auditable
> inventory trail.

## 7. Controlled Production Workflow

**Action:** Move through these stages one at a time:

1. `Lab Processing` to `Coating`
2. `Coating` to `Frame Fitting`
3. `Frame Fitting` to `Quality Check`

**Say while advancing:**

> I will now move the order through Coating, Frame Fitting and Quality Check.
>
> My workflow is explicit and forward-controlled. An order cannot skip a
> required stage, move backward through the normal workflow or return from
> Delivered.
>
> After every transition, I recalculate turnaround time and breach risk using
> the latest operational state.

**Action:** Pause at `Quality Check`.

**Say:**

> The order has reached Quality Check. From here, I can either approve it for
> Dispatch or record a QC failure.

## 8. QC Failure and Rework

**Action:** Select `QC Failed`.

**Action:** Enter this delay reason:

```text
Coating defect detected during final quality check.
```

**Say:**

> I will demonstrate the controlled rework path.
>
> When I select QC Failed, a delay reason becomes mandatory. My API rejects the
> transition if I do not provide one.

**Action:** Confirm the status update.

**Say:**

> The order has automatically moved to Rework Required.
>
> My system increments the QC failure count, records the reason in the audit
> history and attempts to reserve a replacement lens pair.
>
> The failure also becomes an input to the prediction models because rework can
> increase turnaround time and SLA risk.

**Action:** Move from `Rework Required` to `Lab Processing`.

**Say:**

> I can return this order to Lab Processing only through the permitted rework
> transition. I cannot send it directly to dispatch or delivery.

## 9. Alerts and Email

**Action:** Close the order panel and return to **Risk pulse**.

**Say:**

> My alert engine creates operational alerts for breached orders and for
> predicted breaches that cross calibrated urgency thresholds.
>
> Each alert includes the reason, recommended action, breach probability and
> delivery status.
>
> I cap and rank the alert feed so that the team sees actionable priorities
> instead of excessive notifications.

### When Email Is Configured

**Action:** Click **Test email** and wait for the success message.

**Say:**

> I have configured SMTP for this environment, so I can send an operational
> test alert directly from the dashboard.
>
> Successful alert deliveries are recorded, and repeated alerts for the same
> order are suppressed for six hours to reduce notification fatigue.

### When Email Is Not Configured

Do not click **Test email**.

**Say:**

> Email is not configured in this environment. My system reports that state
> honestly instead of pretending that an alert was delivered.

## 10. Architecture and Responsible AI

**Action:** Return to the dashboard overview.

**Say:**

> To summarize the architecture, I built the frontend with Next.js and
> TypeScript and the backend with FastAPI.
>
> I use three machine-learning models. The first predicts total turnaround
> time, the second predicts SLA breach probability, and the third forecasts
> store-level lens demand.
>
> I use Ollama with Gemma 3 only as a grounded explanation layer over verified
> system data.
>
> I deliberately keep workflow validation, inventory reservation and stock
> consumption deterministic. This means an AI recommendation cannot create an
> invalid operational state.

## 11. Limitations

**Say:**

> For this prototype, I trained the models on synthetic historical order
> snapshots because real production data was not available.
>
> For a production deployment, I would retrain and calibrate the models using
> real completed-order outcomes, monitor model drift and replace CSV storage
> with a transactional database such as PostgreSQL.
>
> I would also add authentication, role-based access and a scheduled worker for
> reliable background alert delivery.

## 12. Closing

**Say:**

> In conclusion, Eluno LensOps AI manages the complete eyewear order lifecycle
> from intake to delivery.
>
> I use machine learning to forecast demand, predict turnaround time and
> identify SLA risk. I use grounded generative AI to turn those signals into
> clear operational explanations.
>
> At the same time, I use strict workflow and inventory controls to keep every
> action valid, traceable and auditable.
>
> Thank you. This concludes my demonstration of Eluno LensOps AI.

## Quick Recovery Lines

Use these only if something unexpected happens during recording.

**If Ollama is slow:**

> The explanation is generated locally, so response time depends on the
> available machine resources. The operational predictions and workflow remain
> available independently.

**If Ollama is unavailable:**

> Ollama is currently unavailable, so the system has correctly switched to its
> labelled deterministic fallback.

**If the demo order uses an inter-store transfer:**

> Local stock has changed since setup, so the inventory engine has selected an
> inter-store transfer. This demonstrates that fulfillment decisions are based
> on current available quantity rather than hard-coded demo data.

**If an order requires a delay reason while advancing:**

Enter:

```text
Operational review completed; continuing the controlled demo workflow.
```

Then say:

> Because this order has crossed its SLA boundary, my system requires an
> operational reason before allowing further processing.
