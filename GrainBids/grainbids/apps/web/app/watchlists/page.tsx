"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";

import { API_BASE, buildApiHeaders } from "@/lib/api";
import ConfirmDropdownInput from "@/app/_components/confirm-dropdown-input";
import {
  BidRows,
  BidsProGate,
  BidsProHero,
  SectionCard,
  StatusPill,
  ghostBtn,
  goldBtn,
  inputClass,
  labelClass,
  primaryBtn,
  type BidPreviewRow,
} from "@/app/_components/bidspro-ui";

type WatchlistRow = {
  id: string;
  name: string;
  is_active: boolean;
  updated_at: string | null;
  filters_json?: Record<string, string>;
};

type SavedSearchRow = {
  id: string;
  name: string;
  is_active: boolean;
  filters_json: Record<string, string>;
  delivery_months: string[];
  target_cash_price_bu: number | null;
  target_basis: number | null;
  updated_at: string | null;
};

type FacetsResponse = { commodities: string[]; company_names: string[]; locations: string[] };

type SavedSearchForm = {
  name: string;
  commodity_name: string;
  location: string;
  source_name: string;
  delivery_months: string;
  target_cash_price_bu: string;
  target_basis: string;
  is_active: boolean;
};

const headers = buildApiHeaders();
const EMPTY_FORM: SavedSearchForm = {
  name: "", commodity_name: "", location: "", source_name: "",
  delivery_months: "", target_cash_price_bu: "", target_basis: "", is_active: true,
};
const FILTER_LABELS: Record<string, string> = {
  commodity_name: "Grain", location: "Town", source_name: "Company", region: "Region",
};

export default function WatchlistsPage() {
  const [watchlists, setWatchlists] = useState<WatchlistRow[]>([]);
  const [selectedWatchlistId, setSelectedWatchlistId] = useState("");
  const [watchlistPreviewRows, setWatchlistPreviewRows] = useState<BidPreviewRow[]>([]);
  const [watchlistPreviewLabel, setWatchlistPreviewLabel] = useState("");
  const [watchlistLoading, setWatchlistLoading] = useState(false);
  const [newWatchlistName, setNewWatchlistName] = useState("");

  const [savedSearches, setSavedSearches] = useState<SavedSearchRow[]>([]);
  const [selectedSavedSearchId, setSelectedSavedSearchId] = useState("");
  const [savedPreviewRows, setSavedPreviewRows] = useState<BidPreviewRow[]>([]);
  const [savedPreviewLabel, setSavedPreviewLabel] = useState("");
  const [savedLoading, setSavedLoading] = useState(false);
  const [savedForm, setSavedForm] = useState<SavedSearchForm>(EMPTY_FORM);
  const [facets, setFacets] = useState<FacetsResponse>({ commodities: [], company_names: [], locations: [] });

  const [initialLoading, setInitialLoading] = useState(true);
  const [paywalled, setPaywalled] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function init() {
      try {
        const [watchlistRes, savedRes, facetsRes] = await Promise.all([
          fetch(`${API_BASE}/api/watchlists`, { cache: "no-store", headers }),
          fetch(`${API_BASE}/api/saved-searches`, { cache: "no-store", headers }),
          fetch(`${API_BASE}/api/normalized-prices/facets`, { cache: "no-store", headers }),
        ]);
        if (cancelled) return;
        // 402 = no BidsPro entitlement — clear gate, not empty lists.
        if (watchlistRes.status === 402 || savedRes.status === 402) {
          setPaywalled(true);
          return;
        }
        if (!watchlistRes.ok || !savedRes.ok) throw new Error("Could not load your watchlists. The market API may still be waking up — try again in a minute.");
        const watchlistJson = await watchlistRes.json();
        const savedJson = await savedRes.json();
        const watchlistRows: WatchlistRow[] = Array.isArray(watchlistJson.rows) ? watchlistJson.rows : [];
        const savedRows: SavedSearchRow[] = Array.isArray(savedJson.rows) ? savedJson.rows : [];
        setWatchlists(watchlistRows);
        setSavedSearches(savedRows);
        if (watchlistRows.length > 0) setSelectedWatchlistId(watchlistRows[0].id);
        if (savedRows.length > 0) setSelectedSavedSearchId(savedRows[0].id);
        if (facetsRes.ok) {
          const json = await facetsRes.json();
          setFacets({
            commodities: normalizeFacetValues(json?.commodities),
            company_names: normalizeFacetValues(json?.company_names),
            locations: normalizeFacetValues(json?.locations),
          });
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load your watchlists.");
      } finally {
        if (!cancelled) setInitialLoading(false);
      }
    }
    void init();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!selectedSavedSearchId) { setSavedForm(EMPTY_FORM); return; }
    const row = savedSearches.find((item) => item.id === selectedSavedSearchId);
    if (!row) return;
    setSavedForm({
      name: row.name || "",
      commodity_name: row.filters_json?.commodity_name || "",
      location: row.filters_json?.location || "",
      source_name: row.filters_json?.source_name || "",
      delivery_months: (row.delivery_months || []).join(", "),
      target_cash_price_bu: row.target_cash_price_bu == null ? "" : row.target_cash_price_bu.toString(),
      target_basis: row.target_basis == null ? "" : row.target_basis.toString(),
      is_active: row.is_active,
    });
  }, [selectedSavedSearchId, savedSearches]);

  const selectedWatchlist = useMemo(
    () => watchlists.find((row) => row.id === selectedWatchlistId) ?? null,
    [watchlists, selectedWatchlistId],
  );
  const selectedSavedSearch = useMemo(
    () => savedSearches.find((row) => row.id === selectedSavedSearchId) ?? null,
    [savedSearches, selectedSavedSearchId],
  );
  const activeCount = savedSearches.filter((row) => row.is_active).length + watchlists.filter((row) => row.is_active).length;
  const targetCount = savedSearches.filter((row) => row.target_cash_price_bu != null || row.target_basis != null).length;

  function handleMutationStatus(res: Response) {
    if (res.status === 402) { setPaywalled(true); return false; }
    return res.ok;
  }

  async function refreshSavedSearches(preferredId?: string) {
    const res = await fetch(`${API_BASE}/api/saved-searches`, { cache: "no-store", headers });
    if (!handleMutationStatus(res)) throw new Error("Saved searches need BidsPro.");
    const json = await res.json();
    const rows: SavedSearchRow[] = Array.isArray(json.rows) ? json.rows : [];
    setSavedSearches(rows);
    if (rows.length === 0) { setSelectedSavedSearchId(""); return ""; }
    const resolved = preferredId && rows.some((row) => row.id === preferredId) ? preferredId : rows[0].id;
    setSelectedSavedSearchId(resolved);
    return resolved;
  }

  async function refreshWatchlists(preferredId?: string) {
    const res = await fetch(`${API_BASE}/api/watchlists`, { cache: "no-store", headers });
    if (!handleMutationStatus(res)) throw new Error("Watchlists need BidsPro.");
    const json = await res.json();
    const rows: WatchlistRow[] = Array.isArray(json.rows) ? json.rows : [];
    setWatchlists(rows);
    setSelectedWatchlistId(preferredId && rows.some((row) => row.id === preferredId) ? preferredId : rows[0]?.id ?? "");
  }

  async function runWatchlistPreview() {
    if (!selectedWatchlistId) return;
    setWatchlistLoading(true); setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/watchlists/${selectedWatchlistId}/preview?limit=30`, { cache: "no-store", headers });
      if (!handleMutationStatus(res)) return;
      if (!res.ok) throw new Error(`Preview failed (${res.status})`);
      const json = await res.json();
      setWatchlistPreviewRows(Array.isArray(json.rows) ? json.rows : []);
      setWatchlistPreviewLabel(json.watchlist?.name || "Watchlist");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview request failed");
      setWatchlistPreviewRows([]);
    } finally { setWatchlistLoading(false); }
  }

  async function createWatchlist() {
    if (!newWatchlistName.trim()) { setError("Give the watchlist a name first."); return; }
    setSubmitting(true); setError(null); setNotice("");
    try {
      const params = new URLSearchParams({ name: newWatchlistName.trim() });
      if (savedForm.commodity_name) params.set("commodity_name", savedForm.commodity_name);
      if (savedForm.location) params.set("location", savedForm.location);
      if (savedForm.source_name) params.set("source_name", savedForm.source_name);
      const res = await fetch(`${API_BASE}/api/watchlists?${params.toString()}`, { method: "POST", headers });
      if (!handleMutationStatus(res)) return;
      if (!res.ok) throw new Error(`Create failed (${res.status})`);
      const json = await res.json();
      setNewWatchlistName("");
      await refreshWatchlists(String(json.id || ""));
      setNotice("Watchlist created.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally { setSubmitting(false); }
  }

  async function deleteWatchlist() {
    if (!selectedWatchlistId || !window.confirm(`Delete watchlist “${selectedWatchlist?.name ?? ""}”?`)) return;
    setSubmitting(true); setError(null); setNotice("");
    try {
      const res = await fetch(`${API_BASE}/api/watchlists/${selectedWatchlistId}`, { method: "DELETE", headers });
      if (!handleMutationStatus(res)) return;
      if (!res.ok) throw new Error(`Delete failed (${res.status})`);
      setWatchlistPreviewRows([]); setWatchlistPreviewLabel("");
      await refreshWatchlists();
      setNotice("Watchlist deleted.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally { setSubmitting(false); }
  }

  async function runSavedSearchPreview(id = selectedSavedSearchId) {
    if (!id) return;
    setSavedLoading(true); setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/saved-searches/${id}/preview?limit=50`, { cache: "no-store", headers });
      if (!handleMutationStatus(res)) return;
      if (!res.ok) throw new Error(`Preview failed (${res.status})`);
      const json = await res.json();
      setSavedPreviewRows(Array.isArray(json.rows) ? json.rows : []);
      setSavedPreviewLabel(json.saved_search?.name || "Saved search");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Saved search preview failed");
      setSavedPreviewRows([]);
    } finally { setSavedLoading(false); }
  }

  async function createSavedSearch() {
    if (!savedForm.name.trim()) { setError("Saved search name is required."); return; }
    setSubmitting(true); setError(null); setNotice("");
    try {
      const params = new URLSearchParams({ name: savedForm.name.trim() });
      setOptionalFilterParams(params, savedForm);
      const res = await fetch(`${API_BASE}/api/saved-searches?${params.toString()}`, { method: "POST", headers });
      if (!handleMutationStatus(res)) return;
      if (!res.ok) throw new Error(`Create failed (${res.status})`);
      const json = await res.json();
      const resolvedId = await refreshSavedSearches(String(json.id || "") || undefined);
      if (resolvedId) await runSavedSearchPreview(resolvedId);
      setNotice(`Saved search created: ${savedForm.name.trim()}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally { setSubmitting(false); }
  }

  async function updateSavedSearch() {
    if (!selectedSavedSearchId) return;
    setSubmitting(true); setError(null); setNotice("");
    try {
      const params = new URLSearchParams();
      if (savedForm.name.trim()) params.set("name", savedForm.name.trim());
      setOptionalFilterParams(params, savedForm);
      params.set("is_active", savedForm.is_active ? "true" : "false");
      const res = await fetch(`${API_BASE}/api/saved-searches/${selectedSavedSearchId}?${params.toString()}`, { method: "PATCH", headers });
      if (!handleMutationStatus(res)) return;
      if (!res.ok) throw new Error(`Update failed (${res.status})`);
      const resolvedId = await refreshSavedSearches(selectedSavedSearchId);
      if (resolvedId) await runSavedSearchPreview(resolvedId);
      setNotice("Saved search updated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    } finally { setSubmitting(false); }
  }

  async function deleteSavedSearch() {
    if (!selectedSavedSearchId || !window.confirm(`Delete saved search “${selectedSavedSearch?.name ?? ""}”?`)) return;
    setSubmitting(true); setError(null); setNotice("");
    try {
      const res = await fetch(`${API_BASE}/api/saved-searches/${selectedSavedSearchId}`, { method: "DELETE", headers });
      if (!handleMutationStatus(res)) return;
      if (!res.ok) throw new Error(`Delete failed (${res.status})`);
      setSavedPreviewRows([]); setSavedPreviewLabel("");
      await refreshSavedSearches();
      setNotice("Saved search deleted.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally { setSubmitting(false); }
  }

  function clearSavedSearchForm() {
    setSelectedSavedSearchId(""); setSavedForm(EMPTY_FORM);
    setSavedPreviewRows([]); setSavedPreviewLabel(""); setError(null); setNotice("");
  }

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 sm:py-10">
      <BidsProHero
        eyebrow="Watchlists · BidsPro"
        title="Your bids, saved."
        body="Save the grain, town, company and delivery months you actually sell into — then run the search any time and see the best matching bids first."
        stats={[
          { label: "Saved searches", value: initialLoading ? "…" : String(savedSearches.length) },
          { label: "Watchlists", value: initialLoading ? "…" : String(watchlists.length) },
          { label: "With a target price", value: initialLoading ? "…" : String(targetCount) },
        ]}
      >
        <div className="mt-5 flex flex-wrap gap-3">
          <Link href="/best-bids" className={goldBtn}>Search best bids</Link>
          <Link href="/alerts" className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-cream/30 px-5 py-2.5 text-sm font-bold text-cream transition hover:bg-cream/10">
            Price alerts
          </Link>
        </div>
      </BidsProHero>

      {paywalled ? (
        <BidsProGate
          feature="Watchlists & saved searches"
          includes={["Saved searches by grain, town and company", "Delivery-month scopes", "Target cash price and basis", "Price alerts when your target hits"]}
        />
      ) : initialLoading ? (
        <p className="mt-6 rounded-card border border-field-900/10 bg-cream px-5 py-8 text-sm text-field-900/60 shadow-card" role="status">
          Loading your watchlists…
        </p>
      ) : (
        <>
          {notice ? <p className="mt-5 rounded-2xl bg-field-100 px-4 py-3 text-sm font-semibold text-field-800" role="status">{notice}</p> : null}
          {error ? (
            <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-rose-50 px-4 py-3 text-sm text-rose-800" role="alert">
              <span>{error}</span>
              <button type="button" onClick={() => window.location.reload()} className="font-bold underline">Try again</button>
            </div>
          ) : null}

          <SectionCard
            eyebrow="Saved searches"
            title="Run a saved search"
            body="Pick a search to see its best matching bids, or build a new one below. Targets flag bids that hit your price."
            action={<span className="rounded-full bg-field-50 px-3 py-1.5 text-xs font-bold text-field-800">{activeCount} active</span>}
          >
            {savedSearches.length === 0 ? (
              <p className="mt-5 rounded-2xl bg-field-50 px-4 py-5 text-sm leading-6 text-field-900/65">
                No saved searches yet. Build your first one in the form below — for example, corn near your town for the months you want to sell.
              </p>
            ) : (
              <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {savedSearches.map((row) => (
                  <button
                    key={row.id}
                    type="button"
                    onClick={() => setSelectedSavedSearchId(row.id)}
                    aria-pressed={row.id === selectedSavedSearchId}
                    className={`rounded-2xl border p-4 text-left transition ${row.id === selectedSavedSearchId ? "border-field-700 bg-field-50 ring-2 ring-field-100" : "border-field-900/10 bg-cream hover:border-field-700/50"}`}
                  >
                    <span className="flex items-start justify-between gap-2">
                      <span className="font-semibold text-field-900">{row.name}</span>
                      <StatusPill active={row.is_active} />
                    </span>
                    <span className="mt-2 block text-xs leading-5 text-field-900/55">{filterSummary(row.filters_json, row.delivery_months)}</span>
                    {row.target_cash_price_bu != null || row.target_basis != null ? (
                      <span className="mt-2 block text-xs font-bold text-field-700">
                        Target {row.target_cash_price_bu != null ? `$${row.target_cash_price_bu.toFixed(2)}/bu` : ""}
                        {row.target_cash_price_bu != null && row.target_basis != null ? " · " : ""}
                        {row.target_basis != null ? `${row.target_basis >= 0 ? "+" : "−"}$${Math.abs(row.target_basis).toFixed(2)} basis` : ""}
                      </span>
                    ) : null}
                  </button>
                ))}
              </div>
            )}

            <div className="mt-5 flex flex-wrap gap-2">
              <button type="button" onClick={() => void runSavedSearchPreview()} disabled={!selectedSavedSearchId || savedLoading} className={primaryBtn}>
                {savedLoading ? "Running…" : "Run preview"}
              </button>
              <button type="button" onClick={clearSavedSearchForm} className={ghostBtn}>New saved search</button>
              <Link href="/alerts" className={ghostBtn}>Set an alert on this search</Link>
            </div>

            <BidRows
              rows={savedPreviewRows}
              emptyMessage={savedPreviewLabel ? `No bids matched “${savedPreviewLabel}” on the current board.` : "Run a preview to see the best matching bids here."}
              targetCash={selectedSavedSearch?.target_cash_price_bu}
              targetBasis={selectedSavedSearch?.target_basis}
            />
          </SectionCard>

          <SectionCard
            eyebrow={selectedSavedSearchId ? "Edit" : "Create"}
            title={selectedSavedSearchId ? "Edit saved search" : "New saved search"}
            body="Leave a field on “Any” to widen the search. Delivery months keep alerts to the months you want to sell in."
          >
            <div className="mt-5 grid gap-4 md:grid-cols-2">
              <label><span className={labelClass}>Name</span>
                <input value={savedForm.name} onChange={(e) => setSavedForm((p) => ({ ...p, name: e.target.value }))} className={inputClass} placeholder="Corn near home — fall delivery" />
              </label>
              <label><span className={labelClass}>Grain</span>
                <select value={savedForm.commodity_name} onChange={(e) => setSavedForm((p) => ({ ...p, commodity_name: e.target.value }))} className={inputClass}>
                  <option value="">Any grain</option>
                  {facets.commodities.map((value) => <option key={value} value={value}>{value}</option>)}
                </select>
              </label>
              <label><span className={labelClass}>Town</span>
                <ConfirmDropdownInput value={savedForm.location}
                  onChange={(v) => setSavedForm((p) => ({ ...p, location: v }))}
                  placeholder="Any town — start typing" ariaLabel="Town" className={inputClass}
                  extraSuggestions={facets.locations.map((value) => ({ label: value, detail: "Town — tap to confirm", icon: "📍" }))} />
              </label>
              <label><span className={labelClass}>Company</span>
                <ConfirmDropdownInput value={savedForm.source_name}
                  onChange={(v) => setSavedForm((p) => ({ ...p, source_name: v }))}
                  placeholder="Any company — start typing" ariaLabel="Company" className={inputClass}
                  places={false}
                  extraSuggestions={facets.company_names.map((value) => ({ label: value, detail: "Company — tap to confirm" }))} />
              </label>
              <label><span className={labelClass}>Delivery months</span>
                <input value={savedForm.delivery_months} onChange={(e) => setSavedForm((p) => ({ ...p, delivery_months: e.target.value }))} className={inputClass} placeholder="October 2026, November 2026" />
              </label>
              <div className="grid grid-cols-2 gap-3">
                <label><span className={labelClass}>Target cash $/bu</span>
                  <input type="number" step="0.01" value={savedForm.target_cash_price_bu} onChange={(e) => setSavedForm((p) => ({ ...p, target_cash_price_bu: e.target.value }))} className={inputClass} placeholder="Optional" />
                </label>
                <label><span className={labelClass}>Target basis $</span>
                  <input type="number" step="0.01" value={savedForm.target_basis} onChange={(e) => setSavedForm((p) => ({ ...p, target_basis: e.target.value }))} className={inputClass} placeholder="Optional" />
                </label>
              </div>
            </div>
            <label className="mt-4 flex items-center gap-2 text-sm font-medium text-field-900">
              <input type="checkbox" checked={savedForm.is_active} onChange={(e) => setSavedForm((p) => ({ ...p, is_active: e.target.checked }))} className="h-4 w-4 accent-[#256b3a]" />
              Active — include this search in alerts
            </label>
            <div className="mt-5 flex flex-wrap gap-2">
              {selectedSavedSearchId ? (
                <>
                  <button type="button" onClick={() => void updateSavedSearch()} disabled={submitting} className={primaryBtn}>Save changes</button>
                  <button type="button" onClick={() => void deleteSavedSearch()} disabled={submitting} className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-rose-300 bg-rose-50 px-4 py-2.5 text-sm font-semibold text-rose-700 disabled:opacity-50">Delete</button>
                </>
              ) : (
                <button type="button" onClick={() => void createSavedSearch()} disabled={submitting} className={goldBtn}>Create saved search</button>
              )}
              <button type="button" onClick={clearSavedSearchForm} className={ghostBtn}>Clear form</button>
            </div>
          </SectionCard>

          <SectionCard
            eyebrow="Watchlists"
            title="Quick watchlists"
            body="A lighter list for one grain, town or company. Run it to preview matching bids instantly."
          >
            <div className="mt-5 flex flex-wrap items-end gap-3">
              <label className="min-w-[240px] flex-1">
                <span className={labelClass}>Watchlist</span>
                <select value={selectedWatchlistId} onChange={(e) => setSelectedWatchlistId(e.target.value)} className={inputClass}>
                  {watchlists.length === 0 ? <option value="">No watchlists yet</option> : watchlists.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
                </select>
              </label>
              <button type="button" onClick={() => void runWatchlistPreview()} disabled={!selectedWatchlistId || watchlistLoading} className={primaryBtn}>
                {watchlistLoading ? "Running…" : "Run preview"}
              </button>
              <button type="button" onClick={() => void deleteWatchlist()} disabled={!selectedWatchlistId || submitting} className={ghostBtn}>Delete</button>
            </div>
            {selectedWatchlist ? (
              <p className="mt-3 flex flex-wrap items-center gap-2 text-xs text-field-900/55">
                <StatusPill active={selectedWatchlist.is_active} />
                <span>{filterSummary(selectedWatchlist.filters_json ?? {}, [])}</span>
              </p>
            ) : null}
            <BidRows
              rows={watchlistPreviewRows}
              emptyMessage={watchlistPreviewLabel ? `No bids matched “${watchlistPreviewLabel}” on the current board.` : "Run a watchlist preview to see matching bids here."}
            />
            <div className="mt-5 flex flex-wrap items-end gap-3 border-t border-field-900/5 pt-5">
              <label className="min-w-[240px] flex-1">
                <span className={labelClass}>New watchlist name</span>
                <input value={newWatchlistName} onChange={(e) => setNewWatchlistName(e.target.value)} className={inputClass} placeholder="Uses the grain / town / company picked above" />
              </label>
              <button type="button" onClick={() => void createWatchlist()} disabled={submitting} className={goldBtn}>Create watchlist</button>
            </div>
          </SectionCard>
        </>
      )}
    </main>
  );
}

function filterSummary(filters: Record<string, string>, deliveryMonths: string[]): string {
  const parts = Object.entries(filters)
    .filter(([key, value]) => FILTER_LABELS[key] && value)
    .map(([key, value]) => `${FILTER_LABELS[key]}: ${value}`);
  if (deliveryMonths.length > 0) parts.push(`Delivery: ${deliveryMonths.join(", ")}`);
  return parts.length > 0 ? parts.join(" · ") : "All bids on the board";
}

function normalizeFacetValues(values: unknown): string[] {
  if (!Array.isArray(values)) return [];
  const map = new Map<string, string>();
  for (const raw of values) {
    if (typeof raw !== "string") continue;
    const value = raw.trim().replace(/\s+/g, " ");
    if (!value || value.toLowerCase() === "nan") continue;
    const key = value.toLowerCase();
    if (!map.has(key)) map.set(key, value);
  }
  return Array.from(map.values()).sort((a, b) => a.localeCompare(b));
}

function setOptionalFilterParams(params: URLSearchParams, form: SavedSearchForm) {
  if (form.commodity_name.trim()) params.set("commodity_name", form.commodity_name.trim());
  if (form.location.trim()) params.set("location", form.location.trim());
  if (form.source_name.trim()) params.set("source_name", form.source_name.trim());
  if (form.delivery_months.trim()) params.set("delivery_months", form.delivery_months.trim());
  if (form.target_cash_price_bu.trim()) params.set("target_cash_price_bu", form.target_cash_price_bu.trim());
  if (form.target_basis.trim()) params.set("target_basis", form.target_basis.trim());
}
