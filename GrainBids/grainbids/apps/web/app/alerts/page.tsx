"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { API_BASE, buildApiHeaders } from "@/lib/api";
import {
  BidsProGate,
  BidsProHero,
  SectionCard,
  StatusPill,
  ghostBtn,
  goldBtn,
  inputClass,
  labelClass,
  primaryBtn,
} from "@/app/_components/bidspro-ui";

type AlertRuleRow = {
  id: string;
  rule_type: string;
  comparison_operator: string;
  threshold_value: number;
  location: string | null;
  saved_search_id: string | null;
  delivery_months: string[];
  channels?: string[];
  is_active: boolean;
  last_triggered_at: string | null;
  open_alert_count: number;
};

type SavedSearchRow = { id: string; name: string; delivery_months: string[] };

type RecentAlert = {
  id: string;
  triggered_at: string | null;
  status: string;
  message: string;
  rule_type: string;
  comparison_operator: string;
  threshold_value: number;
  location: string | null;
  saved_search_id: string | null;
  delivery_months: string[];
};

const RULE_LABELS: Record<string, string> = {
  cash_price_bu: "Cash price",
  basis: "Basis",
  basis_change: "Basis change",
  cash_price_bu_change: "Cash price change",
};
const OPERATOR_LABELS: Record<string, string> = {
  ">=": "is at least",
  "<=": "is at most",
  ">": "goes above",
  "<": "falls below",
  "=": "equals",
};
const STATUS_LABELS: Record<string, string> = {
  new: "New", open: "Open", pending: "Pending", acknowledged: "Acknowledged", resolved: "Resolved",
};

function ruleSentence(ruleType: string, operator: string, threshold: string | number, location?: string | null, savedSearchName?: string) {
  const unit = ruleType.includes("change") ? "$/bu move" : "$/bu";
  const scope = savedSearchName ? ` in “${savedSearchName}”` : location ? ` at ${location}` : " on any bid";
  return `Alert me when ${RULE_LABELS[ruleType] ?? ruleType} ${OPERATOR_LABELS[operator] ?? operator} $${Number(threshold).toFixed(2)}${unit === "$/bu" ? "/bu" : ` (${unit})`}${scope}.`;
}

export default function AlertsPage() {
  const headers = useMemo(() => buildApiHeaders(), []);
  const [rules, setRules] = useState<AlertRuleRow[]>([]);
  const [savedSearches, setSavedSearches] = useState<SavedSearchRow[]>([]);
  const [alerts, setAlerts] = useState<RecentAlert[]>([]);
  const [openOnly, setOpenOnly] = useState(true);
  const [initialLoading, setInitialLoading] = useState(true);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [paywalled, setPaywalled] = useState(false);
  const [activeAlertId, setActiveAlertId] = useState("");
  const [activeRuleId, setActiveRuleId] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [ruleFilter, setRuleFilter] = useState("all");
  const [searchText, setSearchText] = useState("");
  const [newRuleType, setNewRuleType] = useState("cash_price_bu");
  const [newRuleOperator, setNewRuleOperator] = useState(">=");
  const [newRuleThreshold, setNewRuleThreshold] = useState("");
  const [newRuleLocation, setNewRuleLocation] = useState("");
  const [newRuleSavedSearchId, setNewRuleSavedSearchId] = useState("");
  const [newRuleDeliveryMonths, setNewRuleDeliveryMonths] = useState("");
  const [newRuleInApp, setNewRuleInApp] = useState(true);
  const [newRuleEmail, setNewRuleEmail] = useState(true);
  const [notifyPermission, setNotifyPermission] = useState<string>(
    typeof Notification !== "undefined" ? Notification.permission : "unsupported");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const openOnlyQuery = openOnly ? "&open_only=true" : "";
      const [rulesRes, alertsRes, savedSearchesRes] = await Promise.all([
        fetch(`${API_BASE}/api/alerts/rules`, { cache: "no-store", headers }),
        fetch(`${API_BASE}/api/alerts/recent?limit=25${openOnlyQuery}`, { cache: "no-store", headers }),
        fetch(`${API_BASE}/api/saved-searches`, { cache: "no-store", headers }),
      ]);
      // 402 = no BidsPro entitlement — clear gate, not empty tables.
      if (rulesRes.status === 402 || alertsRes.status === 402 || savedSearchesRes.status === 402) {
        setPaywalled(true);
        return;
      }
      if (!rulesRes.ok || !alertsRes.ok) throw new Error("Could not load your alerts. The market API may still be waking up — try again in a minute.");
      setPaywalled(false);
      const rulesJson = await rulesRes.json();
      const alertsJson = await alertsRes.json();
      const savedSearchesJson = savedSearchesRes.ok ? await savedSearchesRes.json() : { rows: [] };
      setRules(rulesJson.rows || []);
      setAlerts(alertsJson.rows || []);
      setSavedSearches(savedSearchesJson.rows || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load your alerts.");
    } finally {
      setLoading(false);
      setInitialLoading(false);
    }
  }, [headers, openOnly]);

  useEffect(() => { void loadData(); }, [loadData]);

  useEffect(() => {
    if (!newRuleSavedSearchId) return;
    const selected = savedSearches.find((row) => row.id === newRuleSavedSearchId);
    if (selected && selected.delivery_months.length > 0) {
      setNewRuleDeliveryMonths(selected.delivery_months.join(", "));
    }
  }, [newRuleSavedSearchId, savedSearches]);

  async function updateAlertStatus(alertId: string, status: "acknowledged" | "resolved") {
    setActiveAlertId(alertId); setMessage(""); setError("");
    try {
      const res = await fetch(`${API_BASE}/api/alerts/${alertId}/status?status=${status}`, { method: "PATCH", headers });
      if (res.status === 402) { setPaywalled(true); return; }
      const json = await res.json();
      if (!res.ok) throw new Error(typeof json.detail === "string" ? json.detail : "Failed to update alert");
      setMessage(`Alert ${STATUS_LABELS[json.status] ?? json.status}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update alert");
    } finally { setActiveAlertId(""); }
  }

  async function createAlertRule() {
    setError(""); setMessage("");
    const threshold = Number(newRuleThreshold);
    if (!newRuleThreshold.trim() || !Number.isFinite(threshold)) {
      setError("Enter a target price or basis first — for example 6.50 for $6.50/bu.");
      return;
    }
    const params = new URLSearchParams({
      rule_type: newRuleType,
      threshold_value: String(threshold),
      comparison_operator: newRuleOperator,
    });
    if (newRuleLocation.trim()) params.set("location", newRuleLocation.trim());
    if (newRuleSavedSearchId) params.set("saved_search_id", newRuleSavedSearchId);
    if (newRuleDeliveryMonths.trim()) params.set("delivery_months", newRuleDeliveryMonths.trim());
    const channels = [newRuleInApp ? "in_app" : "", newRuleEmail ? "email" : ""].filter(Boolean);
    if (channels.length === 0) { setError("Pick at least one way to be notified — in-app or email."); return; }
    params.set("channels", channels.join(","));
    try {
      const res = await fetch(`${API_BASE}/api/alerts/rules?${params.toString()}`, { method: "POST", headers });
      if (res.status === 402) { setPaywalled(true); return; }
      const json = await res.json();
      if (!res.ok) throw new Error(typeof json.detail === "string" ? json.detail : "Failed to create alert rule");
      setMessage("Alert created. It will trigger when a matching bid hits your target.");
      setNewRuleThreshold("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create alert rule");
    }
  }

  async function toggleAlertRule(rule: AlertRuleRow) {
    setActiveRuleId(rule.id); setMessage(""); setError("");
    try {
      const res = await fetch(`${API_BASE}/api/alerts/rules/${rule.id}?is_active=${rule.is_active ? "false" : "true"}`, { method: "PATCH", headers });
      if (res.status === 402) { setPaywalled(true); return; }
      if (!res.ok) throw new Error(`Update failed (${res.status})`);
      setMessage(rule.is_active ? "Alert paused." : "Alert active again.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update alert");
    } finally { setActiveRuleId(""); }
  }

  async function deleteAlertRule(rule: AlertRuleRow) {
    if (!window.confirm("Delete this alert?")) return;
    setActiveRuleId(rule.id); setMessage(""); setError("");
    try {
      const res = await fetch(`${API_BASE}/api/alerts/rules/${rule.id}`, { method: "DELETE", headers });
      if (res.status === 402) { setPaywalled(true); return; }
      if (!res.ok) throw new Error(`Delete failed (${res.status})`);
      setMessage("Alert deleted.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete alert");
    } finally { setActiveRuleId(""); }
  }

  const visibleAlerts = alerts.filter((alert) => {
    if (statusFilter !== "all" && alert.status !== statusFilter) return false;
    if (ruleFilter !== "all" && alert.rule_type !== ruleFilter) return false;
    const text = searchText.trim().toLowerCase();
    if (!text) return true;
    return [alert.location, alert.message, RULE_LABELS[alert.rule_type] ?? alert.rule_type]
      .some((value) => (value || "").toLowerCase().includes(text));
  });
  const uniqueRuleTypes = Array.from(new Set(alerts.map((a) => a.rule_type).filter(Boolean))).sort();
  const savedSearchById = new Map(savedSearches.map((row) => [row.id, row.name]));
  const openAlertCount = rules.reduce((sum, rule) => sum + (rule.open_alert_count || 0), 0);
  const selectedSavedSearchName = savedSearchById.get(newRuleSavedSearchId);

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 sm:py-10">
      <BidsProHero
        eyebrow="Price alerts · BidsPro"
        title="Know when your price hits."
        body="Set a target cash price or basis, scope it to a saved search and the delivery months you want to sell in, and GrainBids flags the bid when it gets there."
        stats={[
          { label: "Active alerts", value: initialLoading ? "…" : String(rules.filter((r) => r.is_active).length) },
          { label: "Open alert events", value: initialLoading ? "…" : String(openAlertCount) },
          { label: "Saved searches", value: initialLoading ? "…" : String(savedSearches.length) },
        ]}
      >
        <div className="mt-5 flex flex-wrap gap-3">
          <Link href="/watchlists" className={goldBtn}>Watchlists & saved searches</Link>
          <Link href="/best-bids" className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-white/30 px-5 py-2.5 text-sm font-bold text-cream transition hover:bg-white/10">
            Search best bids
          </Link>
        </div>
      </BidsProHero>

      {paywalled ? (
        <BidsProGate
          feature="Price alerts"
          includes={["Target cash price alerts", "Basis alerts", "Saved-search and delivery-month scopes", "Watchlists & saved searches"]}
        />
      ) : initialLoading ? (
        <p className="mt-6 rounded-card border border-black/10 bg-white px-5 py-8 text-sm text-black/60 shadow-card" role="status">Loading your alerts…</p>
      ) : (
        <>
          {message ? <p className="mt-5 rounded-2xl bg-field-100 px-4 py-3 text-sm font-semibold text-field-800" role="status">{message}</p> : null}
          {error ? (
            <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-rose-50 px-4 py-3 text-sm text-rose-800" role="alert">
              <span>{error}</span>
              <button type="button" onClick={() => void loadData()} className="font-bold underline">Try again</button>
            </div>
          ) : null}

          <SectionCard
            eyebrow="New alert"
            title="Set a target"
            body="Pick what to watch, set the number, and scope it to a saved search so you only hear about bids you would actually take."
          >
            <div className="mt-5 grid gap-4 md:grid-cols-3">
              <label><span className={labelClass}>Watch</span>
                <select value={newRuleType} onChange={(e) => setNewRuleType(e.target.value)} className={inputClass}>
                  <option value="cash_price_bu">Cash price</option>
                  <option value="basis">Basis</option>
                  <option value="basis_change">Basis change</option>
                  <option value="cash_price_bu_change">Cash price change</option>
                </select>
              </label>
              <label><span className={labelClass}>When it</span>
                <select value={newRuleOperator} onChange={(e) => setNewRuleOperator(e.target.value)} className={inputClass}>
                  <option value=">=">is at least</option>
                  <option value=">">goes above</option>
                  <option value="<=">is at most</option>
                  <option value="<">falls below</option>
                  <option value="=">equals</option>
                </select>
              </label>
              <label><span className={labelClass}>Target ($/bu)</span>
                <input value={newRuleThreshold} onChange={(e) => setNewRuleThreshold(e.target.value)} inputMode="decimal" placeholder="e.g. 6.50" className={inputClass} />
              </label>
              <label><span className={labelClass}>Saved search</span>
                <select value={newRuleSavedSearchId} onChange={(e) => setNewRuleSavedSearchId(e.target.value)} className={inputClass}>
                  <option value="">All bids (no saved search)</option>
                  {savedSearches.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
                </select>
              </label>
              <label><span className={labelClass}>Town (optional)</span>
                <input value={newRuleLocation} onChange={(e) => setNewRuleLocation(e.target.value)} placeholder="Any town" className={inputClass} />
              </label>
              <label><span className={labelClass}>Delivery months (optional)</span>
                <input value={newRuleDeliveryMonths} onChange={(e) => setNewRuleDeliveryMonths(e.target.value)} placeholder="October 2026, November 2026" className={inputClass} />
              </label>
            </div>
            <p className="mt-4 rounded-2xl bg-field-50 px-4 py-3 text-sm font-medium text-field-900" aria-live="polite">
              {newRuleThreshold.trim() && Number.isFinite(Number(newRuleThreshold))
                ? ruleSentence(newRuleType, newRuleOperator, newRuleThreshold, newRuleLocation.trim() || null, selectedSavedSearchName)
                : "Enter a target and your alert will read like this: “Alert me when cash price is at least $6.50/bu.”"}
            </p>
            {savedSearches.length === 0 ? (
              <p className="mt-3 text-sm text-black/60">
                No saved searches yet — <Link href="/watchlists" className="font-semibold text-field-700 hover:underline">create one</Link> to scope alerts to your grain, town and delivery months.
              </p>
            ) : null}
            <div className="mt-4 flex flex-wrap items-center gap-5 text-sm font-medium text-field-900">
              <span className="text-black/60">Notify me:</span>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={newRuleInApp} onChange={(e) => setNewRuleInApp(e.target.checked)} className="h-4 w-4 accent-[#256b3a]" />
                In-app
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={newRuleEmail} onChange={(e) => setNewRuleEmail(e.target.checked)} className="h-4 w-4 accent-[#256b3a]" />
                Email
              </label>
              {notifyPermission === "default" ? (
                <button type="button" className="font-semibold text-field-700 underline"
                  onClick={() => { void Notification.requestPermission().then(setNotifyPermission); }}>
                  Enable browser notifications
                </button>
              ) : notifyPermission === "granted" ? (
                <span className="text-black/55">Browser notifications on</span>
              ) : null}
            </div>
            <div className="mt-5">
              <button type="button" onClick={() => void createAlertRule()} className={goldBtn}>Create alert</button>
            </div>
          </SectionCard>

          <SectionCard
            eyebrow="Your alerts"
            title="Alert rules"
            body="Pause an alert without deleting it. Open events count bids currently hitting the target."
            action={<button type="button" disabled={loading} onClick={() => void loadData()} className={ghostBtn}>{loading ? "Refreshing…" : "Refresh"}</button>}
          >
            {rules.length === 0 ? (
              <p className="mt-5 rounded-2xl bg-field-50 px-4 py-5 text-sm leading-6 text-black/65">
                No alerts yet. Set your first target above — most people start with a cash price on a saved search.
              </p>
            ) : (
              <div className="mt-5 grid gap-3 md:grid-cols-2">
                {rules.map((rule) => (
                  <article key={rule.id} className="rounded-2xl border border-black/10 bg-white p-4">
                    <div className="flex items-start justify-between gap-3">
                      <p className="font-semibold leading-6 text-field-900">
                        {ruleSentence(rule.rule_type, rule.comparison_operator, rule.threshold_value, rule.location, rule.saved_search_id ? savedSearchById.get(rule.saved_search_id) : undefined)}
                      </p>
                      <StatusPill active={rule.is_active} />
                    </div>
                    <dl className="mt-3 grid grid-cols-3 gap-2 text-center">
                      <div className="rounded-xl bg-field-50 px-2 py-2">
                        <dd className="font-bold tabular-nums text-field-900">{rule.open_alert_count}</dd>
                        <dt className="text-[11px] font-medium text-black/55">Open events</dt>
                      </div>
                      <div className="rounded-xl bg-field-50 px-2 py-2">
                        <dd className="truncate text-sm font-bold text-field-900">{rule.delivery_months?.length ? rule.delivery_months.join(", ") : "Any month"}</dd>
                        <dt className="text-[11px] font-medium text-black/55">Delivery</dt>
                      </div>
                      <div className="rounded-xl bg-field-50 px-2 py-2">
                        <dd className="truncate text-sm font-bold text-field-900">{rule.last_triggered_at ? new Date(rule.last_triggered_at).toLocaleDateString("en-CA", { month: "short", day: "numeric" }) : "Never"}</dd>
                        <dt className="text-[11px] font-medium text-black/55">Last triggered</dt>
                      </div>
                    </dl>
                    <p className="mt-3 text-xs font-medium text-black/55">
                      Notify: {(rule.channels?.length ? rule.channels : ["in_app", "email"])
                        .map((c) => (c === "in_app" ? "In-app" : "Email")).join(" + ")}
                    </p>
                    <div className="mt-4 flex flex-wrap gap-2">
                      <button type="button" disabled={activeRuleId === rule.id} onClick={() => void toggleAlertRule(rule)} className={ghostBtn}>
                        {rule.is_active ? "Pause" : "Activate"}
                      </button>
                      <button type="button" disabled={activeRuleId === rule.id} onClick={() => void deleteAlertRule(rule)} className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-rose-300 bg-rose-50 px-4 py-2.5 text-sm font-semibold text-rose-700 disabled:opacity-50">
                        Delete
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </SectionCard>

          <SectionCard
            eyebrow="History"
            title="Alert events"
            body="Bids that hit your targets. Acknowledge one to clear it from the open list, or resolve it once you have acted."
          >
            <div className="mt-5 grid gap-3 md:grid-cols-4">
              <label className="flex items-center gap-2 text-sm font-medium text-field-900">
                <input type="checkbox" checked={openOnly} onChange={(e) => setOpenOnly(e.target.checked)} className="h-4 w-4 accent-[#256b3a]" />
                Open events only
              </label>
              <label><span className="sr-only">Status</span>
                <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className={inputClass}>
                  <option value="all">All statuses</option>
                  {Object.entries(STATUS_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
              </label>
              <label><span className="sr-only">Alert type</span>
                <select value={ruleFilter} onChange={(e) => setRuleFilter(e.target.value)} className={inputClass}>
                  <option value="all">All alert types</option>
                  {uniqueRuleTypes.map((ruleType) => <option key={ruleType} value={ruleType}>{RULE_LABELS[ruleType] ?? ruleType}</option>)}
                </select>
              </label>
              <label><span className="sr-only">Search events</span>
                <input value={searchText} onChange={(e) => setSearchText(e.target.value)} placeholder="Search town or message" className={inputClass} />
              </label>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <p className="text-xs text-black/55">Showing {visibleAlerts.length} of {alerts.length} events.</p>
              {alerts.some((a) => ["new", "open", "pending"].includes(a.status)) ? (
                <button type="button" className="text-xs font-bold text-field-700 underline"
                  onClick={() => { void fetch(`${API_BASE}/api/alerts/ack-all`, { method: "POST", headers }).then(() => loadData()); }}>
                  Mark all read
                </button>
              ) : null}
            </div>
            {visibleAlerts.length === 0 ? (
              <p className="mt-4 rounded-2xl bg-field-50 px-4 py-5 text-sm text-black/65">
                {alerts.length === 0 ? "No alert events yet — when a bid hits a target, it shows up here." : "No events match those filters."}
              </p>
            ) : (
              <ol className="mt-4 divide-y divide-black/5 overflow-hidden rounded-2xl border border-black/10">
                {visibleAlerts.map((alert) => (
                  <li key={alert.id} className="flex flex-wrap items-center gap-3 bg-white px-4 py-4 sm:px-5">
                    <div className="min-w-0 flex-1">
                      <p className="flex flex-wrap items-center gap-2 font-semibold text-field-900">
                        {RULE_LABELS[alert.rule_type] ?? alert.rule_type} {OPERATOR_LABELS[alert.comparison_operator] ?? alert.comparison_operator} ${Number(alert.threshold_value).toFixed(2)}/bu
                        <StatusPill active={["new", "open", "pending"].includes(alert.status)} label={STATUS_LABELS[alert.status] ?? alert.status} />
                      </p>
                      <p className="mt-1 text-sm leading-6 text-black/65">{alert.message}</p>
                      <p className="mt-1 text-xs text-black/50">
                        {alert.triggered_at ? new Date(alert.triggered_at).toLocaleString("en-CA") : "—"}
                        {alert.location ? ` · ${alert.location}` : ""}
                        {alert.saved_search_id && savedSearchById.get(alert.saved_search_id) ? ` · ${savedSearchById.get(alert.saved_search_id)}` : ""}
                      </p>
                    </div>
                    <div className="flex shrink-0 gap-2">
                      <button type="button" disabled={activeAlertId === alert.id || alert.status === "acknowledged" || alert.status === "resolved"} onClick={() => void updateAlertStatus(alert.id, "acknowledged")} className={ghostBtn}>
                        Acknowledge
                      </button>
                      <button type="button" disabled={activeAlertId === alert.id || alert.status === "resolved"} onClick={() => void updateAlertStatus(alert.id, "resolved")} className={primaryBtn}>
                        Resolve
                      </button>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </SectionCard>
        </>
      )}
    </main>
  );
}
