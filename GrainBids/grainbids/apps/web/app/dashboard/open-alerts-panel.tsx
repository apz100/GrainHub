"use client";

import { useEffect, useState } from "react";
import {
  FetchErrorNotice,
  SkeletonTableRows,
  useSlowLoad,
  WakingApiNotice,
} from "../_components/fetch-states";
import { API_BASE, buildApiHeaders, getApiConfigError } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";

type RecentAlert = {
  id: string;
  triggered_at: string | null;
  status: "new" | "open" | "pending" | "acknowledged" | "resolved" | string;
  message: string;
  rule_type: string;
  comparison_operator: string;
  threshold_value: number;
  location: string | null;
};

export default function OpenAlertsPanel() {
  const headers = buildApiHeaders();
  const configError = getApiConfigError({ requireOrg: true });
  const [alerts, setAlerts] = useState<RecentAlert[]>([]);
  const [openOnly, setOpenOnly] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [activeAlertId, setActiveAlertId] = useState("");
  const slowLoad = useSlowLoad(loading);

  async function loadAlerts() {
    if (configError) {
      setError(configError);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const openOnlyQuery = openOnly ? "&open_only=true" : "";
      const res = await fetchResilient(`${API_BASE}/api/alerts/recent?limit=12${openOnlyQuery}`, { cache: "no-store", headers });
      const json = await res.json();
      if (!res.ok) {
        throw new Error(typeof json.detail === "string" ? json.detail : "Failed to load alerts");
      }
      setAlerts(json.rows || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  async function updateAlertStatus(alertId: string, status: "acknowledged" | "resolved") {
    setActiveAlertId(alertId);
    setMessage("");
    setError("");
    try {
      const res = await fetchResilient(`${API_BASE}/api/alerts/${alertId}/status?status=${status}`, { method: "PATCH", headers, retries: 0 });
      const json = await res.json();
      if (!res.ok) {
        throw new Error(typeof json.detail === "string" ? json.detail : "Failed to update alert");
      }
      setMessage(`Alert updated to ${json.status}.`);
      await loadAlerts();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setActiveAlertId("");
    }
  }

  useEffect(() => {
    if (configError) {
      setError(configError);
      return;
    }
    loadAlerts().catch((err) => setError(String(err)));
  }, [openOnly, configError]);

  return (
    <section className="mt-4 rounded-xl border border-field-900/10 bg-cream/85 p-4 shadow-sm">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-[0.12em] text-field-900/70">Open Alerts</h2>
          <p className="mt-1 text-xs text-field-900/55">Acknowledge or resolve alerts directly from the dashboard.</p>
        </div>
        <button
          disabled={loading}
          onClick={() => loadAlerts()}
          className="rounded-md border border-field-900/20 bg-cream px-3 py-2 text-xs disabled:opacity-50"
        >
          {loading ? "Loading…" : "Refresh"}
        </button>
      </div>
      <label className="mt-3 inline-flex items-center gap-2 text-xs text-field-900/70">
        <input
          type="checkbox"
          checked={openOnly}
          onChange={(event) => setOpenOnly(event.target.checked)}
          className="h-4 w-4 rounded border border-field-900/20"
        />
        Show open alerts only
      </label>

      {message ? <p className="mt-3 text-sm text-field-700">{message}</p> : null}
      {slowLoad ? <WakingApiNotice className="mt-3" /> : null}
      {error && !loading ? (
        <FetchErrorNotice className="mt-3" message={error} onRetry={() => void loadAlerts()} />
      ) : null}

      <div className="mt-4 overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
              <th className="px-2 py-2">When</th>
              <th className="px-2 py-2">Rule</th>
              <th className="px-2 py-2">Status</th>
              <th className="px-2 py-2">Message</th>
              <th className="px-2 py-2">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && alerts.length === 0 ? (
              <SkeletonTableRows columns={5} rows={3} />
            ) : alerts.length === 0 ? (
              <tr>
                <td className="px-2 py-4 text-field-900/55" colSpan={5}>
                  {error ? "Alerts could not be loaded — use Retry above." : "No alerts."}
                </td>
              </tr>
            ) : (
              alerts.map((alert) => (
                <tr key={alert.id} className="border-b border-field-900/5">
                  <td className="px-2 py-2">{alert.triggered_at ? new Date(alert.triggered_at).toLocaleString() : "-"}</td>
                  <td className="px-2 py-2">
                    {alert.rule_type} {alert.comparison_operator} {alert.threshold_value}
                    {alert.location ? ` @ ${alert.location}` : ""}
                  </td>
                  <td className="px-2 py-2">{alert.status}</td>
                  <td className="px-2 py-2">{alert.message}</td>
                  <td className="px-2 py-2">
                    <div className="flex gap-2">
                      <button
                        disabled={activeAlertId === alert.id || alert.status === "acknowledged" || alert.status === "resolved"}
                        onClick={() => updateAlertStatus(alert.id, "acknowledged")}
                        className="rounded-md border border-field-900/20 bg-cream px-2 py-1 text-xs disabled:opacity-50"
                      >
                        Acknowledge
                      </button>
                      <button
                        disabled={activeAlertId === alert.id || alert.status === "resolved"}
                        onClick={() => updateAlertStatus(alert.id, "resolved")}
                        className="rounded-md border border-field-900/20 bg-field-900 px-2 py-1 text-xs text-cream disabled:opacity-50"
                      >
                        Resolve
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
