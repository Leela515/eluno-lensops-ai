"use client";

import { useEffect, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

interface DashboardSummary{
  active_orders: number;
  in_house_orders: number;
  inter_store_transfer_orders: number;
  external_procurement_orders: number;
  sla_breaches: number;
  high_risk_orders: number;
  medium_risk_orders: number;
  low_risk_orders: number;
}

interface Order{
  order_id: string;
  customer_name: string;
  store_location: string;
  order_source?: string;
  frame?: string;
  lens_type: string;
  lens_index: string;
  coating: string;
  current_status: string;
  inventory_status: string;
  inventory_fulfillment?: {
    fulfillment_type?: string;
    reservation_status?: string;
    source_stores?: string[];
    destination_store?: string;
    transfer_lead_hours?: number;
    reservations?: InventoryEvidence[];
  };
  remaining_hours: number;
  sla_breached: boolean;
  predicted_risk_level: string;
  breach_probability: number;
  prediction_reason: string;
  recommended_action: string;
  model_used: string;
  tat_model_used?: string;
  hours_in_current_stage: number;
  status_history_count: number;
  predicted_total_tat_hours?: number;
  predicted_remaining_tat_hours?: number;
  predicted_completion_at?: string;
  predicted_sla_variance_hours?: number;
  allowed_status_transitions: string[];
  delay_reason_required_for: string[];
  ai_features?: Record<string, string | number | boolean>;
  operational_assistance?: OperationalAssistance;
  status_history?: StatusHistoryEvent[];
}

interface InventoryEvidence {
  reservation_id: string;
  inventory_id: string;
  eye: string;
  quantity: number;
  source_store: string;
  status: string;
  on_hand_at_reservation?: number | null;
  available_before_reservation?: number | null;
  current_on_hand_quantity?: number | null;
  current_reserved_quantity?: number | null;
  current_available_quantity?: number | null;
  reserved_at: string;
  consumed_at?: string;
}

interface StatusHistoryEvent {
  history_id: string;
  status: string;
  changed_at: string;
  changed_by: string;
  delay_reason?: string;
  notes?: string;
}

interface OperationalAssistance {
  decision: string;
  urgency: string;
  recommended_next_status?: string | null;
  actions: string[];
  rationale: string[];
  confidence: number;
  based_on_models: string[];
  guardrail: string;
}

interface Alert{
  order_id: string;
  severity: string;
  message: string;
  breach_probability: number;
  reason: string;
  recommended_action: string;
  alert_channel: string;
  delivery_status: string;
}

interface InventoryResult {
  availability: string;
  explanation: string;
  next_step: string;
  left_available: boolean;
  right_available: boolean;
  fulfillment_type: string;
  source_stores: string[];
  destination_store: string;
  transfer_lead_hours: number;
  demand_intelligence?: {
    power_band: string;
    predicted_90_day_orders: number;
    predicted_30_day_units: number;
    local_available_quantity: number;
    target_stock_units: number;
    recommended_reorder_units: number;
    estimated_days_of_cover: number;
    stockout_risk: string;
    recommendation: string;
    model_used: string;
  };
}

interface InventoryRecommendation {
  inventory_id: string;
  store_location: string;
  lens_type: string;
  lens_index: string;
  coating: string;
  power_range: string;
  available_quantity: number;
  predicted_30_day_units: number;
  target_stock_units: number;
  recommended_reorder_units: number;
  priority: string;
}

interface AiExplanation {
  ai_summary: string;
  risk_explanation: string;
  generated_actions: string[];
  watch_signals: string[];
  confidence_note: string;
  generation_source: string;
  generation_model: string;
  fallback_used: boolean;
  model_used: string;
  tat_model_used: string;
  predicted_total_tat_hours: number;
  predicted_remaining_tat_hours: number;
  predicted_completion_at: string;
  predicted_sla_variance_hours: number;
  ai_features: Record<string, string | number | boolean>;
}

interface IntegrationHealth {
  ollama: {
    configured: boolean;
    available: boolean;
    model: string;
    provider: string;
  };
  email: {
    configured: boolean;
    channel: string;
    smtp_host?: string | null;
    smtp_port: number;
    security: string;
    from?: string | null;
    to?: string | null;
  };
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail =
      body && typeof body.detail === "string"
        ? body.detail
        : `Request failed with status ${response.status}`;
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

function formatHours(value: number | undefined): string {
  return Number.isFinite(value) ? `${value} hrs` : "Calculating...";
}

function slaLabel(remainingHours: number): string {
  return remainingHours < 0 ? "SLA overdue" : "SLA remaining";
}

function formatSlaHours(remainingHours: number, compact = false): string {
  const hours = `${Math.abs(remainingHours)}h`;
  if (remainingHours < 0) {
    return compact ? `Overdue ${hours}` : hours;
  }
  return compact ? `${hours} left` : hours;
}

function formatCompletion(value: string | undefined): string {
  if (!value) return "Calculating...";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Calculating..." : date.toLocaleString();
}

function formatDateTime(value: string | undefined): string {
  if (!value) return "Not recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function riskTone(risk: string): string {
  if (risk === "CRITICAL") return "risk-critical";
  if (risk === "HIGH") return "risk-high";
  if (risk === "MEDIUM") return "risk-medium";
  return "risk-low";
}

function inventoryLabel(value: string): string {
  return value.replaceAll("_", " ").toLowerCase();
}

export default function Home() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [inventoryRecommendations, setInventoryRecommendations] = useState<
    InventoryRecommendation[]
  >([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [lensTypeFilter, setLensTypeFilter] = useState("");
  const [storeFilter, setStoreFilter] = useState("");
  const [lensType, setLensType] = useState("Single Vision");
  const [lensIndex, setLensIndex] = useState("1.56");
  const [coating, setCoating] = useState("Standard");
  const [leftSphere, setLeftSphere] = useState("-2.50");
  const [rightSphere, setRightSphere] = useState("-2.50");
  const [inventoryResult, setInventoryResult] = useState<InventoryResult | null>(null);
  const [selectedOrder, setSelectedOrder] = useState<Order | null>(null);
  const [newStatus, setNewStatus] = useState("Lab Processing");
  const [delayReason, setDelayReason] = useState("");
  const [updateNotes, setUpdateNotes] = useState("");
  const [aiExplanation, setAiExplanation] = useState<AiExplanation | null>(null);
  const [integrationHealth, setIntegrationHealth] =
    useState<IntegrationHealth | null>(null);
  const [emailTestStatus, setEmailTestStatus] = useState("");
  const [isTestingEmail, setIsTestingEmail] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isCheckingInventory, setIsCheckingInventory] = useState(false);
  const [isCreatingOrder, setIsCreatingOrder] = useState(false);
  const [isUpdatingStatus, setIsUpdatingStatus] = useState(false);
  const [error, setError] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [orderSource, setOrderSource] = useState("Store");
  const [frame, setFrame] = useState("");
  const [intakeStore, setIntakeStore] = useState("HSR Layout");
  useEffect(() => {
    Promise.all([
      fetchJson<DashboardSummary>(`${API_URL}/dashboard/summary`),
      fetchJson<Order[]>(`${API_URL}/dashboard/orders`),
      fetchJson<Alert[]>(`${API_URL}/alerts`),
      fetchJson<InventoryRecommendation[]>(
        `${API_URL}/inventory/ai-recommendations`
      ),
      fetchJson<IntegrationHealth>(`${API_URL}/integrations/health`),
    ])
      .then(([
        summaryData,
        orderData,
        alertData,
        recommendationData,
        integrationData,
      ]) => {
        setSummary(summaryData);
        setOrders(orderData);
        setAlerts(alertData);
        setInventoryRecommendations(recommendationData);
        setIntegrationHealth(integrationData);
      })
      .catch((requestError: Error) => setError(requestError.message));
  }, []);

  if (!summary) {
    if (error) {
      return (
        <div className="dashboard-shell flex min-h-screen items-center justify-center px-6">
          <div className="load-failure">
            <p className="eyebrow">Connection unavailable</p>
            <h1>LensOps could not load.</h1>
            <p>{error}</p>
            <button onClick={() => window.location.reload()} className="primary-action">
              Retry connection
            </button>
          </div>
        </div>
      );
    }
    return (
      <div className="dashboard-shell flex min-h-screen items-center justify-center">
        <div className="text-center">
          <div className="mx-auto mb-5 h-12 w-12 animate-spin rounded-full border-2 border-white/10 border-t-[#b9f542]" />
          <p className="eyebrow">Synchronizing operations</p>
          <p className="mt-2 text-sm text-white/50">Loading LensOps intelligence</p>
        </div>
      </div>
    );
  }

  const filteredOrders = orders.filter((order) => {
  const matchesStatus =
    statusFilter === "" || order.current_status === statusFilter;

  const matchesLensType =
    lensTypeFilter === "" || order.lens_type === lensTypeFilter;

  const matchesStore =
    storeFilter === "" || order.store_location === storeFilter;

  return matchesStatus && matchesLensType && matchesStore;
});

  async function checkInventory() {
    const left = Number(leftSphere);
    const right = Number(rightSphere);

    setIsCheckingInventory(true);
    try {
      const data = await fetchJson<InventoryResult>(`${API_URL}/inventory/check`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          lens_type: lensType,
          lens_index: lensIndex,
          coating: coating,
          left_sphere: left,
          right_sphere: right,
          required_power: Math.min(left, right),
          store_location: intakeStore,
        }),
      });
      setInventoryResult(data);
      setError("");
    } catch (requestError) {
      setError((requestError as Error).message);
    } finally {
      setIsCheckingInventory(false);
    }
  }

  async function updateOrderStatus() {
    if (!selectedOrder) return;

    setIsUpdatingStatus(true);
    try {
      const updatedOrder = await fetchJson<Order>(
        `${API_URL}/orders/${selectedOrder.order_id}/status`,
        {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          new_status: newStatus,
          changed_by: "Ops Team",
          delay_reason: delayReason,
          notes: updateNotes,
        }),
        }
      );

      setSelectedOrder(updatedOrder);
      setNewStatus(updatedOrder.allowed_status_transitions[0] ?? "");
      setDelayReason("");
      setUpdateNotes("");

      const [refreshedOrders, refreshedSummary, refreshedAlerts] = await Promise.all([
        fetchJson<Order[]>(`${API_URL}/dashboard/orders`),
        fetchJson<DashboardSummary>(`${API_URL}/dashboard/summary`),
        fetchJson<Alert[]>(`${API_URL}/alerts`),
      ]);

      setOrders(refreshedOrders);
      setSummary(refreshedSummary);
      setAlerts(refreshedAlerts);
      setError("");
    } catch (requestError) {
      setError((requestError as Error).message);
    } finally {
      setIsUpdatingStatus(false);
    }
  }

  async function explainOrder() {
    if (!selectedOrder) return;

    setIsGenerating(true);
    try {
      const data = await fetchJson<AiExplanation>(
        `${API_URL}/ai/explain-order/${selectedOrder.order_id}`,
        { method: "POST" }
      );
      setAiExplanation(data);
      setError("");
    } catch (requestError) {
      setError((requestError as Error).message);
    } finally {
      setIsGenerating(false);
    }
  }

  async function openOrder(orderId: string) {
    try {
      const latestOrder = await fetchJson<Order>(`${API_URL}/orders/${orderId}`);
      setSelectedOrder(latestOrder);
      setNewStatus(latestOrder.allowed_status_transitions[0] ?? "");
      setDelayReason("");
      setUpdateNotes("");
      setAiExplanation(null);
      setError("");
    } catch (requestError) {
      setError((requestError as Error).message);
    }
  }

  async function createOrder() {
    setIsCreatingOrder(true);
    try {
      const createdOrder = await fetchJson<Order>(`${API_URL}/orders`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          customer_name: customerName,
          store_location: intakeStore,
          order_source: orderSource,
          frame,
          lens_type: lensType,
          lens_index: lensIndex,
          coating,
          left_sphere: Number(leftSphere),
          right_sphere: Number(rightSphere),
          created_by: "Store Staff",
        }),
      });

      const refreshedSummary = await fetchJson<DashboardSummary>(
        `${API_URL}/dashboard/summary`
      );
      setOrders((currentOrders) => [createdOrder, ...currentOrders]);
      setSummary(refreshedSummary);
      setSelectedOrder(createdOrder);
      setNewStatus(createdOrder.allowed_status_transitions[0] ?? "");
      setCustomerName("");
      setFrame("");
      setError("");
    } catch (requestError) {
      setError((requestError as Error).message);
    } finally {
      setIsCreatingOrder(false);
    }
  }

  async function testEmailIntegration() {
    setIsTestingEmail(true);
    try {
      const result = await fetchJson<{ delivery_status: string }>(
        `${API_URL}/integrations/email/test`,
        { method: "POST" }
      );
      setEmailTestStatus(
        result.delivery_status === "SENT"
          ? "Test email sent successfully"
          : result.delivery_status
      );
      setError("");
    } catch (requestError) {
      setEmailTestStatus("");
      setError((requestError as Error).message);
    } finally {
      setIsTestingEmail(false);
    }
  }

  return (
    <main className="dashboard-shell min-h-screen text-[#edf2ee]">
      <div className="dashboard-grid" />
      <div className="relative mx-auto max-w-[1540px] px-4 pb-20 pt-5 sm:px-6 lg:px-10">
        <header className="topbar">
          <div className="flex items-center gap-3">
            <div className="brand-mark" aria-hidden="true">
              <span />
              <span />
            </div>
            <div>
              <p className="brand-name">ELUNO</p>
              <p className="brand-subtitle">LENS OPERATIONS INTELLIGENCE</p>
            </div>
          </div>
          <div className="hidden items-center gap-3 sm:flex">
            <span className={`live-indicator ${integrationHealth?.ollama.available ? "" : "model-offline"}`}>
              <i /> {integrationHealth?.ollama.available
                ? `${integrationHealth.ollama.provider} / ${integrationHealth.ollama.model}`
                : "Generative fallback"}
            </span>
            <span className={`live-indicator ${integrationHealth?.email.configured ? "" : "model-offline"}`}>
              <i /> {integrationHealth?.email.configured
                ? `Email / ${integrationHealth.email.to}`
                : "Email not configured"}
            </span>
            <span className="live-indicator"><i /> LIVE SYSTEM</span>
            <span className="topbar-date">
              {new Date().toLocaleDateString("en-US", {
                month: "short",
                day: "numeric",
                year: "numeric",
              })}
            </span>
          </div>
        </header>

        {error && (
          <div className="error-banner">
            <span>System notice</span>
            <p>{error}</p>
          </div>
        )}

        <section className="hero">
          <div className="relative z-10 max-w-3xl">
            <p className="eyebrow">AI-assisted order orchestration</p>
            <h1>
              Every lens order.
              <br />
              <span>Seen before it slips.</span>
            </h1>
            <p className="hero-copy">
              One decision surface for inventory, fulfillment, production and
              SLA risk across the complete eyewear order lifecycle.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <a href="#order-intake" className="primary-action">
                Create new order <span>+</span>
              </a>
              <a href="#active-orders" className="secondary-action">
                View operations
              </a>
            </div>
          </div>
          <div className="lens-orbit" aria-hidden="true">
            <div className="orbit-ring orbit-ring-one" />
            <div className="orbit-ring orbit-ring-two" />
            <div className="lens-core">
              <span>{summary.active_orders}</span>
              <small>LIVE ORDERS</small>
            </div>
            <span className="orbit-label orbit-label-one">TAT MODEL</span>
            <span className="orbit-label orbit-label-two">DEMAND AI</span>
            <span className="orbit-label orbit-label-three">SLA RISK</span>
          </div>
        </section>

        <section className="metric-strip">
          <MetricCard label="Active orders" value={summary.active_orders} note="Across 4 stores" accent="lime" />
          <MetricCard label="SLA breaches" value={summary.sla_breaches} note="Needs intervention" accent="coral" />
          <MetricCard label="High risk" value={summary.high_risk_orders} note="Predicted by ML" accent="amber" />
          <MetricCard label="In-house" value={summary.in_house_orders} note="Fulfilled locally" accent="cyan" />
          <MetricCard label="Transfers" value={summary.inter_store_transfer_orders} note="Network inventory" accent="violet" />
          <MetricCard label="External" value={summary.external_procurement_orders} note="Supplier dependent" accent="slate" />
        </section>

        <section id="active-orders" className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
          <div className="panel overflow-hidden">
            <div className="panel-header">
              <div>
                <p className="eyebrow">Live workflow</p>
                <h2>Order command queue</h2>
              </div>
              <span className="count-chip">{filteredOrders.length} visible</span>
            </div>
            <div className="filter-row">
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="">All stages</option>
                <option value="Order Created">Order Created</option>
                <option value="Inventory Check">Inventory Check</option>
                <option value="Lens Allocation">Lens Allocation</option>
                <option value="Lab Processing">Lab Processing</option>
                <option value="Coating">Coating</option>
                <option value="Frame Fitting">Frame Fitting</option>
                <option value="Quality Check">Quality Check</option>
                <option value="QC Failed">QC Failed</option>
                <option value="Rework Required">Rework Required</option>
                <option value="Dispatch">Dispatch</option>
                <option value="Delivered">Delivered</option>
              </select>
              <select value={lensTypeFilter} onChange={(e) => setLensTypeFilter(e.target.value)}>
                <option value="">All lens types</option>
                <option value="Single Vision">Single Vision</option>
                <option value="Progressive">Progressive</option>
                <option value="Bifocal">Bifocal</option>
              </select>
              <select value={storeFilter} onChange={(e) => setStoreFilter(e.target.value)}>
                <option value="">All stores</option>
                <option value="HSR Layout">HSR Layout</option>
                <option value="Indiranagar">Indiranagar</option>
                <option value="Koramangala">Koramangala</option>
                <option value="Whitefield">Whitefield</option>
              </select>
            </div>
            <div className="overflow-x-auto">
              <table className="ops-table min-w-[980px]">
                <thead>
                  <tr>
                    <th>Order</th>
                    <th>Lens specification</th>
                    <th>Stage</th>
                    <th>Fulfillment</th>
                    <th>SLA left</th>
                    <th>AI risk</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredOrders.slice(0, 20).map((order) => (
                    <tr key={order.order_id}>
                      <td>
                        <button onClick={() => openOrder(order.order_id)} className="order-link">
                          {order.order_id}
                        </button>
                        <span className="table-secondary">{order.store_location}</span>
                      </td>
                      <td>
                        <span className="table-primary">{order.lens_type}</span>
                        <span className="table-secondary">{order.lens_index} / {order.coating}</span>
                      </td>
                      <td><span className="stage-chip">{order.current_status}</span></td>
                      <td>
                        <span className="table-primary capitalize">{inventoryLabel(order.inventory_status)}</span>
                        <span className="table-secondary">{formatHours(order.predicted_total_tat_hours)} TAT</span>
                      </td>
                      <td>
                        <span className={order.remaining_hours < 0 ? "sla-negative" : "table-primary"}>
                          {formatSlaHours(order.remaining_hours, true)}
                        </span>
                      </td>
                      <td>
                        <div className="flex items-center gap-3">
                          <span className={`risk-pill ${riskTone(order.predicted_risk_level)}`}>
                            {order.predicted_risk_level}
                          </span>
                          <span className="probability">{Math.round(order.breach_probability * 100)}%</span>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {filteredOrders.length === 0 && (
                    <tr>
                      <td colSpan={6}>
                        <EmptyState
                          title="No orders match these filters"
                          detail="Clear or change the filters to return to the live queue."
                        />
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <aside className="panel alert-panel">
            <div className="panel-header">
              <div>
                <p className="eyebrow">Priority signal</p>
                <h2>Risk pulse</h2>
              </div>
              <div className="flex items-center gap-3">
                <button
                  onClick={testEmailIntegration}
                  disabled={isTestingEmail || !integrationHealth?.email.configured}
                  className="integration-action"
                >
                  {isTestingEmail ? "Sending..." : "Test email"}
                </button>
                <span className="pulse-dot" />
              </div>
            </div>
            {emailTestStatus && (
              <p className="integration-success">{emailTestStatus}</p>
            )}
            <div className="alert-stack">
              {alerts.slice(0, 6).map((alert, index) => (
                <button
                  key={alert.order_id}
                  onClick={() => openOrder(alert.order_id)}
                  className="alert-card text-left"
                >
                  <div className="alert-rank">{String(index + 1).padStart(2, "0")}</div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-3">
                      <span className="font-semibold text-white">{alert.order_id}</span>
                      <span className={`risk-pill ${alert.severity === "CRITICAL" ? "risk-critical" : "risk-high"}`}>
                        {alert.severity}
                      </span>
                    </div>
                    <p>{alert.reason}</p>
                    <div className="risk-meter"><i style={{ width: `${Math.round(alert.breach_probability * 100)}%` }} /></div>
                    <span className="alert-meta">{Math.round(alert.breach_probability * 100)}% breach probability</span>
                  </div>
                </button>
              ))}
              {alerts.length === 0 && (
                <EmptyState
                  title="No urgent risk signals"
                  detail="Predictive alerts will appear when an order crosses the calibrated threshold."
                />
              )}
            </div>
          </aside>
        </section>

        <section className="mt-6 grid gap-6 xl:grid-cols-2">
          <div id="order-intake" className="panel feature-panel">
            <div className="panel-header">
              <div>
                <p className="eyebrow">Start the intelligence loop</p>
                <h2>New order intake</h2>
              </div>
              <div className="section-number">01</div>
            </div>
            <p className="section-copy">
              The SLA clock, inventory matching, TAT forecast and breach scoring
              begin the instant an order enters the system.
            </p>
            <div className="form-grid">
              <Field label="Customer">
                <input value={customerName} onChange={(e) => setCustomerName(e.target.value)} placeholder="Customer name" />
              </Field>
              <Field label="Frame">
                <input value={frame} onChange={(e) => setFrame(e.target.value)} placeholder="Frame model" />
              </Field>
              <Field label="Destination store">
                <select value={intakeStore} onChange={(e) => setIntakeStore(e.target.value)}>
                  <option value="HSR Layout">HSR Layout</option>
                  <option value="Indiranagar">Indiranagar</option>
                  <option value="Koramangala">Koramangala</option>
                  <option value="Whitefield">Whitefield</option>
                </select>
              </Field>
              <Field label="Order source">
                <select value={orderSource} onChange={(e) => setOrderSource(e.target.value)}>
                  <option value="Store">Store</option>
                  <option value="Website">Website</option>
                  <option value="WhatsApp">WhatsApp</option>
                  <option value="Partner">Partner</option>
                </select>
              </Field>
            </div>
            <button onClick={createOrder} disabled={!customerName.trim() || !frame.trim() || isCreatingOrder} className="primary-action mt-5">
              {isCreatingOrder ? "Creating and scoring..." : "Create and score order"} <span>+</span>
            </button>
          </div>

          <div className="panel feature-panel">
            <div className="panel-header">
              <div>
                <p className="eyebrow">Demand-aware fulfillment</p>
                <h2>Lens availability lab</h2>
              </div>
              <div className="section-number">02</div>
            </div>
            <p className="section-copy">
              Check local stock, network availability and predicted demand before allocation.
            </p>
            <div className="form-grid form-grid-three">
              <Field label="Lens type">
                <select value={lensType} onChange={(e) => setLensType(e.target.value)}>
                  <option value="Single Vision">Single Vision</option>
                  <option value="Progressive">Progressive</option>
                  <option value="Bifocal">Bifocal</option>
                </select>
              </Field>
              <Field label="Index">
                <select value={lensIndex} onChange={(e) => setLensIndex(e.target.value)}>
                  <option value="1.56">1.56</option>
                  <option value="1.60">1.60</option>
                  <option value="1.67">1.67</option>
                  <option value="1.74">1.74</option>
                </select>
              </Field>
              <Field label="Coating">
                <select value={coating} onChange={(e) => setCoating(e.target.value)}>
                  <option value="Standard">Standard</option>
                  <option value="Anti Glare">Anti Glare</option>
                  <option value="Blue Cut">Blue Cut</option>
                  <option value="Photochromic">Photochromic</option>
                </select>
              </Field>
              <Field label="Left sphere">
                <input value={leftSphere} onChange={(e) => setLeftSphere(e.target.value)} />
              </Field>
              <Field label="Right sphere">
                <input value={rightSphere} onChange={(e) => setRightSphere(e.target.value)} />
              </Field>
            </div>
            <button onClick={checkInventory} disabled={isCheckingInventory} className="secondary-action mt-5">
              {isCheckingInventory ? "Analyzing inventory..." : "Run availability analysis"}
            </button>
            {inventoryResult && (
              <div className="analysis-result">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="result-status">{inventoryLabel(inventoryResult.availability)}</span>
                  <span className="table-secondary">{inventoryResult.fulfillment_type}</span>
                </div>
                <p>{inventoryResult.explanation}</p>
                <strong>{inventoryResult.next_step}</strong>
                {inventoryResult.demand_intelligence && (
                  <div className="forecast-grid">
                    <Forecast label="30-day demand" value={`${inventoryResult.demand_intelligence.predicted_30_day_units} units`} />
                    <Forecast label="Stockout risk" value={inventoryResult.demand_intelligence.stockout_risk} />
                    <Forecast label="Days of cover" value={`${inventoryResult.demand_intelligence.estimated_days_of_cover}`} />
                    <Forecast label="Reorder" value={`${inventoryResult.demand_intelligence.recommended_reorder_units} units`} />
                  </div>
                )}
              </div>
            )}
          </div>
        </section>

        <section className="panel mt-6 overflow-hidden">
          <div className="panel-header">
            <div>
              <p className="eyebrow">Forecast to shelf</p>
              <h2>AI inventory planning</h2>
              <p className="section-copy !mb-0">The combinations most likely to create future stockouts, ranked by operational impact.</p>
            </div>
            <span className="model-chip">RANDOM FOREST / DEMAND</span>
          </div>
          <div className="inventory-plan-grid">
            {inventoryRecommendations.slice(0, 8).map((item, index) => (
              <article key={item.inventory_id} className="inventory-card">
                <div className="flex items-start justify-between gap-3">
                  <span className="inventory-rank">{String(index + 1).padStart(2, "0")}</span>
                  <span className={`risk-pill ${item.priority === "HIGH" ? "risk-high" : "risk-medium"}`}>{item.priority}</span>
                </div>
                <h3>{item.lens_type} <span>{item.lens_index}</span></h3>
                <p>{item.coating} / {item.power_range}</p>
                <div className="inventory-card-footer">
                  <span>{item.store_location}</span>
                  <strong>+{item.recommended_reorder_units}</strong>
                </div>
                <div className="stock-track">
                  <i style={{ width: `${Math.min(100, (item.available_quantity / Math.max(item.target_stock_units, 1)) * 100)}%` }} />
                </div>
                <small>{item.available_quantity} available / {item.target_stock_units} target</small>
              </article>
            ))}
            {inventoryRecommendations.length === 0 && (
              <div className="inventory-empty">
                <EmptyState
                  title="Inventory is currently well covered"
                  detail="No lens combination requires an AI-recommended reorder."
                />
              </div>
            )}
          </div>
        </section>
      </div>

      {selectedOrder && (
        <div className="modal-backdrop" onMouseDown={() => setSelectedOrder(null)}>
          <div className="order-modal" onMouseDown={(event) => event.stopPropagation()}>
            <div className="modal-hero">
              <div>
                <p className="eyebrow">Order intelligence file</p>
                <h2>{selectedOrder.order_id}</h2>
                <p>{selectedOrder.customer_name} / {selectedOrder.store_location}</p>
              </div>
              <div className="flex items-center gap-3">
                <span className={`risk-pill ${riskTone(selectedOrder.predicted_risk_level)}`}>{selectedOrder.predicted_risk_level}</span>
                <button onClick={() => setSelectedOrder(null)} className="modal-close" aria-label="Close">x</button>
              </div>
            </div>

            <div className="modal-content">
              <div className="modal-metrics">
                <ModalMetric label="Breach probability" value={`${Math.round(selectedOrder.breach_probability * 100)}%`} />
                <ModalMetric label={slaLabel(selectedOrder.remaining_hours)} value={formatSlaHours(selectedOrder.remaining_hours)} />
                <ModalMetric label="Predicted TAT" value={formatHours(selectedOrder.predicted_total_tat_hours)} />
                <ModalMetric label="Time in stage" value={`${selectedOrder.hours_in_current_stage}h`} />
              </div>

              <div className="detail-grid">
                <Detail label="Current stage" value={selectedOrder.current_status} />
                <Detail label="Lens" value={`${selectedOrder.lens_type} / ${selectedOrder.lens_index}`} />
                <Detail label="Coating" value={selectedOrder.coating} />
                <Detail label="Frame" value={selectedOrder.frame || "Not recorded"} />
                <Detail label="Fulfillment" value={selectedOrder.inventory_fulfillment?.fulfillment_type || selectedOrder.inventory_status} />
                <Detail label="Inventory source" value={selectedOrder.inventory_fulfillment?.source_stores?.join(", ") || "Pending"} />
                <Detail label="Reservation" value={selectedOrder.inventory_fulfillment?.reservation_status || "Not reserved"} />
                <Detail label="Predicted completion" value={formatCompletion(selectedOrder.predicted_completion_at)} />
              </div>

              <div className="modal-section">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <p className="eyebrow">Inventory audit</p>
                    <h3>Reservation and consumption evidence</h3>
                  </div>
                  <span className="count-chip">
                    {selectedOrder.inventory_fulfillment?.reservations?.length ?? 0} lens records
                  </span>
                </div>
                {selectedOrder.inventory_fulfillment?.reservations?.length ? (
                  <div className="inventory-evidence-grid">
                    {selectedOrder.inventory_fulfillment.reservations.map((item) => (
                      <article key={item.reservation_id}>
                        <div className="flex items-center justify-between gap-3">
                          <span>{item.eye} / {item.inventory_id}</span>
                          <strong>{item.status}</strong>
                        </div>
                        <div>
                          <InventoryQuantity label="Before reservation" value={item.available_before_reservation} />
                          <InventoryQuantity label="Available now" value={item.current_available_quantity} />
                          <InventoryQuantity label="On hand before" value={item.on_hand_at_reservation} />
                          <InventoryQuantity label="On hand now" value={item.current_on_hand_quantity} />
                        </div>
                        <small>{item.source_store} / reserved {formatDateTime(item.reserved_at)}</small>
                      </article>
                    ))}
                  </div>
                ) : (
                  <EmptyState
                    title="No inventory movement yet"
                    detail="A reservation ledger entry will appear when this order reaches Lens Allocation."
                  />
                )}
              </div>

              <div className="modal-section ai-section">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <p className="eyebrow">Model interpretation</p>
                    <h3>Why this order needs attention</h3>
                  </div>
                  <button onClick={explainOrder} disabled={isGenerating} className="mini-action">
                    {isGenerating ? "Generating..." : "Generate brief"}
                  </button>
                </div>
                <p>{aiExplanation?.ai_summary || selectedOrder.prediction_reason}</p>
                {aiExplanation ? (
                  <>
                    <p>{aiExplanation.risk_explanation}</p>
                    <div className="generated-actions">
                      {aiExplanation.generated_actions.map((action) => (
                        <span key={action}>{action}</span>
                      ))}
                    </div>
                    <small className="generation-meta">
                      Generated by {aiExplanation.generation_source} / {aiExplanation.generation_model}
                      {aiExplanation.fallback_used ? " / fallback active" : ""}
                    </small>
                  </>
                ) : (
                  <strong>{selectedOrder.recommended_action}</strong>
                )}
              </div>

              {selectedOrder.operational_assistance && (
                <div className="modal-section assistant-section">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="eyebrow">Next-best action</p>
                      <h3>{selectedOrder.operational_assistance.decision}</h3>
                    </div>
                    <span className="confidence-chip">
                      {Math.round(selectedOrder.operational_assistance.confidence * 100)}% confidence
                    </span>
                  </div>
                  <div className="action-list">
                    {selectedOrder.operational_assistance.actions.map((action, index) => (
                      <div key={action}><span>{index + 1}</span><p>{action}</p></div>
                    ))}
                  </div>
                </div>
              )}

              <div className="modal-section">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <p className="eyebrow">Lifecycle audit</p>
                    <h3>Order history</h3>
                  </div>
                  <span className="count-chip">
                    {selectedOrder.status_history?.length ?? 0} events
                  </span>
                </div>
                {selectedOrder.status_history?.length ? (
                  <div className="order-timeline">
                    {[...selectedOrder.status_history].reverse().map((event) => (
                      <article key={event.history_id}>
                        <i />
                        <div>
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <strong>{event.status}</strong>
                            <time>{formatDateTime(event.changed_at)}</time>
                          </div>
                          <p>{event.notes || `Order moved to ${event.status}`}</p>
                          <small>Changed by {event.changed_by || "System"}</small>
                          {event.delay_reason && (
                            <span className="timeline-delay">Delay reason: {event.delay_reason}</span>
                          )}
                        </div>
                      </article>
                    ))}
                  </div>
                ) : (
                  <EmptyState
                    title="No history has been recorded"
                    detail="Workflow transitions and delay reasons will appear here."
                  />
                )}
              </div>

              <div className="modal-section">
                <p className="eyebrow">Controlled workflow</p>
                <h3>Advance order status</h3>
                <div className="modal-form">
                  <select value={newStatus} onChange={(e) => setNewStatus(e.target.value)} disabled={selectedOrder.allowed_status_transitions.length === 0}>
                    {selectedOrder.allowed_status_transitions.length === 0 ? (
                      <option value="">Workflow complete</option>
                    ) : selectedOrder.allowed_status_transitions.map((status) => (
                      <option key={status} value={status}>{status}</option>
                    ))}
                  </select>
                  <input value={delayReason} onChange={(e) => setDelayReason(e.target.value)} placeholder="Delay reason, when required" />
                  <input value={updateNotes} onChange={(e) => setUpdateNotes(e.target.value)} placeholder="Internal notes" />
                  <button
                    onClick={updateOrderStatus}
                    disabled={isUpdatingStatus || !newStatus || (selectedOrder.delay_reason_required_for.includes(newStatus) && !delayReason.trim())}
                    className="primary-action"
                  >
                    {isUpdatingStatus ? "Applying transition..." : "Confirm transition"}
                  </button>
                </div>
                {selectedOrder.delay_reason_required_for.includes(newStatus) && (
                  <p className="required-note">A delay reason is required for this transition.</p>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}

function MetricCard({ label, value, note, accent }: { label: string; value: number; note: string; accent: string }) {
  return (
    <article className={`metric-card metric-${accent}`}>
      <span className="metric-label">{label}</span>
      <strong>{value}</strong>
      <small>{note}</small>
    </article>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>;
}

function Forecast({ label, value }: { label: string; value: string }) {
  return <div><span>{label}</span><strong>{value}</strong></div>;
}

function ModalMetric({ label, value }: { label: string; value: string }) {
  return <div><span>{label}</span><strong>{value}</strong></div>;
}

function Detail({ label, value }: { label: string; value: string }) {
  return <div><span>{label}</span><strong>{value}</strong></div>;
}

function InventoryQuantity({
  label,
  value,
}: {
  label: string;
  value?: number | null;
}) {
  return <div><span>{label}</span><strong>{value ?? "-"}</strong></div>;
}

function EmptyState({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="empty-state">
      <span>0</span>
      <div>
        <strong>{title}</strong>
        <p>{detail}</p>
      </div>
    </div>
  );
}
