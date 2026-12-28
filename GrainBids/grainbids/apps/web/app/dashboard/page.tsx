"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";

import OpenAlertsPanel from "./open-alerts-panel";
import {
  FetchErrorNotice,
  SkeletonCards,
  SkeletonTableRows,
  useSlowLoad,
  WakingApiNotice,
} from "../_components/fetch-states";
import { API_BASE, buildApiHeaders, getApiConfigError, isAdminRole } from "@/lib/api";
import { fetchResilient, readApiFailure } from "@/lib/fetch-resilient";
import { buyerLocationLabel } from "../_components/bid-regions";

type SummaryResponse = {
  average_basis: number | null;
  row_count: number;
  active_alert_rules: number;
  open_alerts: number;
};

type TopMover = {
  id: string;
  location: string;
  company_name?: string | null;
  commodity_name: string;
  source_name: string | null;
  source_attribution?: string | null;
  currency?: string | null;
  basis_change: number | null;
  cash_price_bu_change: number | null;
  captured_at: string | null;
};

type PreviewRow = {
  id: string;
  company_id?: string | null;
  location_id?: string | null;
  captured_at: string | null;
  location: string;
  company_name?: string | null;
  source_name: string | null;
  source_attribution?: string | null;
  commodity_name: string;
  delivery_label: string | null;
  futures_month: string | null;
  currency?: string | null;
  basis: number | null;
  basis_change: number | null;
  cash_price_bu: number | null;
  cash_price_bu_change: number | null;
  cash_price_mt: number | null;
  cash_price_mt_change: number | null;
  candidate_count?: number;
  selected_source_key?: string | null;
  canonical_reason?: string | null;
  is_canonical?: boolean;
  canonical_rank?: number | null;
};

type MonthlyPreviewGroup = {
  label: string;
  row_count: number;
  top_cash_price_bu: number | null;
  rows: PreviewRow[];
};

type FacetsResponse = {
  commodities: string[];
  locations: string[];
  source_names: string[];
  company_names: string[];
  region_names: string[];
  company_rows?: { id: string; name: string; market_count?: number }[];
  location_rows?: { id: string; name: string; region: string | null; market_count?: number }[];
};

type WatchlistRow = {
  id: string;
  name: string;
  filters_json: Record<string, string>;
  is_active: boolean;
};

type SlaSummary = {
  active_sources: number;
  fresh_sources: number;
  failing_sources: number;
  latest_quality?: {
    parse_success_rate: number;
    rejected_row_count: number;
    missing_required_count: number;
  } | null;
  last_successful_ingestion_run?: {
    started_at: string | null;
  } | null;
};

const COMMODITY_TABS = ["Corn", "Soybeans", "Wheat", "All"] as const;
const EASTERN_ONTARIO_LOCATIONS = new Set(
  [
    "Brinston",
    "Cardinal",
    "Chesterville",
    "Dalkeith",
    "Embrun",
    "Johnstown",
    "Kars",
    "Lansdowne",
    "North Gower",
    "Prescott",
    "Vankleek Hill",
    "Winchester",
  ].map((value) => value.toLowerCase())
);
const EASTERN_ONTARIO_LOCATION_SEARCH_TERMS = [
  "Brinston",
  "Cardinal",
  "Chesterville",
  "Dalkeith",
  "Embrun",
  "Johnstown",
  "Kars",
  "Lansdowne",
  "North Gower",
  "Prescott",
  "Vankleek Hill",
  "Winchester",
];

type FilterState = {
  commodity: string;
  location_id: string;
  company_id: string;
  region: string;
  captured_date: string;
  sort: "captured_desc" | "basis_change_desc" | "basis_desc" | "cash_bu_desc";
  include_non_canonical: boolean;
};

const DEFAULT_FILTERS: FilterState = {
  commodity: "Corn",
  location_id: "",
  company_id: "",
  region: "",
  captured_date: "",
  sort: "captured_desc",
  include_non_canonical: false,
};

export default function DashboardPage() {
  const headers = useMemo(() => buildApiHeaders(), []);
  const configError = useMemo(() => getApiConfigError({ requireOrg: true }), []);
  const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTERS);
  const [facets, setFacets] = useState<FacetsResponse>({
    commodities: [],
    locations: [],
    source_names: [],
    company_names: [],
    region_names: [],
    company_rows: [],
    location_rows: [],
  });
  const [previewRows, setPreviewRows] = useState<PreviewRow[]>([]);
  const [monthlyPreview, setMonthlyPreview] = useState<MonthlyPreviewGroup[]>([]);
  const [movers, setMovers] = useState<TopMover[]>([]);
  const [summary, setSummary] = useState<SummaryResponse | null>(null);
  const [sla, setSla] = useState<SlaSummary | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [loadingMeta, setLoadingMeta] = useState(false);
  const [error, setError] = useState("");
  const [metaError, setMetaError] = useState("");
  const metaLoadedRef = useRef(false);
  const [selectedRowId, setSelectedRowId] = useState<string>("");
  const selectedRow = useMemo(
    () => previewRows.find((row) => row.id === selectedRowId) ?? previewRows[0] ?? null,
    [previewRows, selectedRowId]
  );
  const [watchlistName, setWatchlistName] = useState("");
  const [alertMetric, setAlertMetric] = useState<"cash_price_bu" | "basis">("cash_price_bu");
  const [alertOperator, setAlertOperator] = useState(">=");
  const [alertThreshold, setAlertThreshold] = useState("");
  const [actionMessage, setActionMessage] = useState("");
  const [actionError, setActionError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const canManageAlerts = useMemo(() => isAdminRole(), []);
  const [watchlists, setWatchlists] = useState<WatchlistRow[]>([]);
  const [selectedWatchlistId, setSelectedWatchlistId] = useState("");
  const [watchlistPreviewRows, setWatchlistPreviewRows] = useState<PreviewRow[]>([]);
  const [watchlistPreviewLoading, setWatchlistPreviewLoading] = useState(false);
  const [watchlistPreviewError, setWatchlistPreviewError] = useState("");
  const isSlowLoad = useSlowLoad(loadingPreview || loadingMeta);
  const watchlistSlow = useSlowLoad(watchlistPreviewLoading);
  const canUseDebugView = canManageAlerts;

  useEffect(() => {
    if (configError) {
      setError(configError);
    }
  }, [configError]);

  useEffect(() => {
    if (configError) {
      return;
    }
    // Preview rows first, meta (SLA/facets/watchlists) after: on the
    // free-tier API every parallel heavy query competes with the price
    // table, and facets alone measured a 502 after ~69s live
    // (2026-12-12). Filter dropdowns can arrive a beat later.
    void (async () => {
      await loadMarketData();
      if (!metaLoadedRef.current) {
        metaLoadedRef.current = true;
        await loadMeta();
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters, configError]);

  useEffect(() => {
    if (!selectedRow) return;
    setWatchlistName(`${selectedRow.location} ${selectedRow.commodity_name}`.trim());
    const preferredThreshold = selectedRow.cash_price_bu ?? selectedRow.basis ?? null;
    setAlertThreshold(preferredThreshold == null ? "" : preferredThreshold.toFixed(2));
  }, [selectedRow]);

  async function loadMeta() {
    setLoadingMeta(true);
    setMetaError("");
    try {
      const slaRes = await fetchResilient(`${API_BASE}/api/ingestion/sla`, { cache: "no-store", headers });
      if (slaRes.ok) {
        setSla(await slaRes.json());
      } else {
        setMetaError(`SLA unavailable: ${await readFailure(slaRes)}`);
      }

      const facetsRes = await fetchResilient(`${API_BASE}/api/normalized-prices/facets`, { cache: "no-store", headers });
      if (!facetsRes.ok) {
        setMetaError(`Filter lists unavailable: ${await readFailure(facetsRes)}`);
      } else {
        const rawFacets = await facetsRes.json();
        const sourceNames = normalizeFacetValues(rawFacets?.source_names);
        const companyNames = normalizeFacetValues(rawFacets?.company_names?.length ? rawFacets.company_names : sourceNames);
        const regionNames = normalizeFacetValues(rawFacets?.region_names);
        setFacets({
          commodities: normalizeFacetValues(rawFacets?.commodities),
          locations: normalizeFacetValues(rawFacets?.locations),
          source_names: sourceNames,
          company_names: companyNames,
          region_names: regionNames,
          company_rows: Array.isArray(rawFacets?.company_rows) ? rawFacets.company_rows : [],
          location_rows: Array.isArray(rawFacets?.location_rows) ? rawFacets.location_rows : [],
        });
      }

      await loadWatchlists(selectedWatchlistId || undefined);
    } catch (err) {
      setMetaError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoadingMeta(false);
    }
  }

  async function loadMarketData() {
    setLoadingPreview(true);
    setError((prev) => (prev.startsWith("Missing NEXT_PUBLIC_") ? prev : ""));
    try {
      const enforceEasternOntarioDefault =
        !filters.location_id && !filters.company_id && !filters.region;
      const selectedLocationName =
        (facets.location_rows || []).find((row) => row.id === filters.location_id)?.name || "";
      const baseQuery = buildMarketQuery(filters, selectedLocationName);
      // One multi-location request replaces the old fan-out of one
      // preview query per Eastern Ontario town (12 parallel heavy
      // queries, any single timeout rejecting the whole table).
      const query = enforceEasternOntarioDefault
        ? appendQueryParam(baseQuery, "locations", EASTERN_ONTARIO_LOCATION_SEARCH_TERMS.join(","))
        : baseQuery;
      const previewRes = await fetchResilient(`${API_BASE}/api/normalized-prices/preview${query}&limit=250`, { cache: "no-store", headers });
      if (!previewRes.ok) throw new Error(await readFailure(previewRes));
      const previewRowsRaw: PreviewRow[] = (await previewRes.json()).rows ?? [];
      const preview = enforceEasternOntarioDefault
        ? previewRowsRaw.filter((row: PreviewRow) => isEasternOntarioLocation(row.location))
        : previewRowsRaw;
      setPreviewRows(sortPreviewRowsForDisplay(preview));
      // Rows are on screen; secondary panels load after and fail
      // independently instead of taking the table down with them.
      setLoadingPreview(false);

      const [groupedResult, moversResult, summaryResult] = await Promise.allSettled([
        fetchResilient(`${API_BASE}/api/normalized-prices/preview-grouped${query}&limit=250&rows_per_group=8`, { cache: "no-store", headers }),
        fetchResilient(`${API_BASE}/api/normalized-prices/top-movers${query}&limit=40`, { cache: "no-store", headers }),
        fetchResilient(`${API_BASE}/api/normalized-prices/summary${query}`, { cache: "no-store", headers }),
      ]);
      const secondaryErrors: string[] = [];
      if (groupedResult.status === "fulfilled" && groupedResult.value.ok) {
        const grouped = (await groupedResult.value.json()).groups ?? [];
        const filteredGroups = enforceEasternOntarioDefault
          ? grouped
              .map((group: MonthlyPreviewGroup) => ({
                ...group,
                rows: (group.rows || []).filter((row: PreviewRow) => isEasternOntarioLocation(row.location)),
              }))
              .filter((group: MonthlyPreviewGroup) => group.rows.length > 0)
          : grouped;
        setMonthlyPreview(filteredGroups);
      } else if (groupedResult.status === "fulfilled") {
        secondaryErrors.push(`Monthly preview unavailable: ${await readFailure(groupedResult.value)}`);
      } else {
        secondaryErrors.push("Monthly preview unavailable.");
      }
      if (moversResult.status === "fulfilled" && moversResult.value.ok) {
        const moversRows = (await moversResult.value.json()).rows ?? [];
        const filteredMovers = enforceEasternOntarioDefault
          ? moversRows.filter((row: TopMover) => isEasternOntarioLocation(row.location))
          : moversRows;
        setMovers(filteredMovers.slice(0, 8));
      } else if (moversResult.status === "fulfilled") {
        secondaryErrors.push(`Top movers unavailable: ${await readFailure(moversResult.value)}`);
      } else {
        secondaryErrors.push("Top movers unavailable.");
      }
      if (summaryResult.status === "fulfilled" && summaryResult.value.ok) {
        setSummary(await summaryResult.value.json());
      } else if (summaryResult.status === "fulfilled") {
        secondaryErrors.push(`Summary unavailable: ${await readFailure(summaryResult.value)}`);
      } else {
        secondaryErrors.push("Summary unavailable.");
      }
      if (secondaryErrors.length > 0) {
        setMetaError(secondaryErrors.join(" "));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoadingPreview(false);
    }
  }

  function retryDashboardLoads() {
    void (async () => {
      await loadMarketData();
      await loadMeta();
    })();
  }

  function setCommodityTab(tab: (typeof COMMODITY_TABS)[number]) {
    setFilters((prev) => ({ ...prev, commodity: tab === "All" ? "" : tab }));
  }

  function resetFilters() {
    setFilters(DEFAULT_FILTERS);
  }

  async function runWatchlistPreview() {
    if (!selectedWatchlistId) return;
    await runWatchlistPreviewFor(selectedWatchlistId);
  }

  async function runWatchlistPreviewFor(watchlistId: string) {
    if (!watchlistId) return;
    setWatchlistPreviewLoading(true);
    setWatchlistPreviewError("");
    try {
      const res = await fetchResilient(`${API_BASE}/api/watchlists/${watchlistId}/preview?limit=30`, {
        cache: "no-store",
        headers,
      });
      if (!res.ok) throw new Error(await readFailure(res));
      const payload = await res.json();
      const rows = Array.isArray(payload?.rows) ? payload.rows : [];
      setWatchlistPreviewRows(sortPreviewRowsForDisplay(rows));
    } catch (err) {
      setWatchlistPreviewError(err instanceof Error ? err.message : String(err));
    } finally {
      setWatchlistPreviewLoading(false);
    }
  }

  async function loadWatchlists(preferredId?: string) {
    const watchlistsRes = await fetchResilient(`${API_BASE}/api/watchlists`, { cache: "no-store", headers });
    if (!watchlistsRes.ok) {
      setWatchlists([]);
      setSelectedWatchlistId("");
      return null;
    }
    const payload = await watchlistsRes.json();
    const rows: WatchlistRow[] = Array.isArray(payload?.rows) ? payload.rows : [];
    setWatchlists(rows);
    if (rows.length === 0) {
      setSelectedWatchlistId("");
      return null;
    }
    const resolvedId = preferredId && rows.some((row) => row.id === preferredId) ? preferredId : rows[0].id;
    setSelectedWatchlistId(resolvedId);
    return resolvedId;
  }

  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 sm:py-8">
      <header className="relative mb-5 overflow-hidden rounded-[2rem] bg-field-900 px-5 py-7 text-cream shadow-lift sm:px-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">GrainBids / Market</p>
            <h1 className="mt-2 font-serif text-4xl leading-tight tracking-tight sm:text-5xl">Cash bid dashboard</h1>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-cream/80">
              Cash price and basis by company and town. Futures month is shown as the
              contract reference only — no futures quotes are displayed.
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <StatusBadge summary={sla} />
            <Link href="/sources" className="rounded-full border border-cream/25 bg-cream/10 px-4 py-2 text-sm font-semibold text-cream transition hover:bg-cream/20">
              Sources
            </Link>
          </div>
        </div>
        <dl className="mt-6 grid gap-3 sm:grid-cols-3">
          <div className="rounded-card border border-cream/15 bg-cream/[0.06] p-4">
            <dt className="text-xs uppercase tracking-wide text-cream/65">Rows in view</dt>
            <dd className="mt-1 font-serif text-3xl">{summary?.row_count ?? previewRows.length}</dd>
          </div>
          <div className="rounded-card border border-cream/15 bg-cream/[0.06] p-4">
            <dt className="text-xs uppercase tracking-wide text-cream/65">Average basis</dt>
            <dd className="mt-1 font-serif text-3xl">{formatSigned(summary?.average_basis)}</dd>
          </div>
          <div className="rounded-card border border-cream/15 bg-cream/[0.06] p-4">
            <dt className="text-xs uppercase tracking-wide text-cream/65">Open alerts</dt>
            <dd className="mt-1 font-serif text-3xl">{summary?.open_alerts ?? 0}</dd>
          </div>
        </dl>
      </header>

      {isSlowLoad ? <WakingApiNotice className="mb-4" /> : null}

      <section className="sticky top-14 z-20 rounded-card border border-field-900/10 bg-cream/95 p-4 shadow-card backdrop-blur">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            {COMMODITY_TABS.map((tab) => {
              const active = (filters.commodity || "All").toLowerCase() === tab.toLowerCase();
              return (
                <button
                  key={tab}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setCommodityTab(tab)}
                  className={`rounded-md border px-3 py-1.5 text-xs font-medium ${
                    active ? "border-field-900 bg-field-900 text-cream" : "border-field-900/20 bg-cream text-field-900/70 hover:border-field-700"
                  }`}
                >
                  {tab}
                </button>
              );
            })}
          </div>
          <div className="flex items-center gap-2 text-xs text-field-900/65">
            <span>Rows: {summary?.row_count ?? 0}</span>
            <span>|</span>
            <span>Avg basis: {formatNumber(summary?.average_basis)}</span>
            <span>|</span>
            <span>Open alerts: {summary?.open_alerts ?? 0}</span>
          </div>
        </div>

        <div className="mt-3 grid gap-2 md:grid-cols-[1fr_1fr_1fr_1fr_160px_160px]">
          <select
            aria-label="Location"
            value={filters.location_id}
            onChange={(event) => setFilters((prev) => ({ ...prev, location_id: event.target.value }))}
            className="rounded-md border border-field-900/15 bg-cream px-3 py-2 text-sm"
          >
            <option value="">All locations</option>
            {(facets.location_rows || []).map((location) => (
              <option key={location.id} value={location.id}>
                {location.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Company"
            value={filters.company_id}
            onChange={(event) => setFilters((prev) => ({ ...prev, company_id: event.target.value }))}
            className="rounded-md border border-field-900/15 bg-cream px-3 py-2 text-sm"
          >
            <option value="">All companies</option>
            {(facets.company_rows || []).map((source) => (
              <option key={source.id} value={source.id}>
                {source.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Region"
            value={filters.region}
            onChange={(event) => setFilters((prev) => ({ ...prev, region: event.target.value }))}
            className="rounded-md border border-field-900/15 bg-cream px-3 py-2 text-sm"
          >
            <option value="">All regions</option>
            {facets.region_names.map((region) => (
              <option key={region} value={region}>
                {region}
              </option>
            ))}
          </select>
          <select
            aria-label="Sort order"
            value={filters.sort}
            onChange={(event) => setFilters((prev) => ({ ...prev, sort: event.target.value as FilterState["sort"] }))}
            className="rounded-md border border-field-900/15 bg-cream px-3 py-2 text-sm"
          >
            <option value="captured_desc">Newest first</option>
            <option value="basis_change_desc">Biggest basis change</option>
            <option value="basis_desc">Highest basis</option>
            <option value="cash_bu_desc">Highest cash/bu</option>
          </select>
          <input
            type="date"
            aria-label="Captured date"
            value={filters.captured_date}
            onChange={(event) => setFilters((prev) => ({ ...prev, captured_date: event.target.value }))}
            className="rounded-md border border-field-900/15 bg-cream px-3 py-2 text-sm"
          />
          <button type="button" onClick={resetFilters} className="rounded-md border border-field-900/20 bg-cream px-3 py-2 text-sm">
            Reset
          </button>
        </div>
        {canUseDebugView ? (
          <label className="mt-2 inline-flex items-center gap-2 text-xs text-field-900/65">
            <input
              type="checkbox"
              checked={filters.include_non_canonical}
              onChange={(event) =>
                setFilters((prev) => ({ ...prev, include_non_canonical: event.target.checked }))
              }
              className="h-4 w-4 rounded border border-field-900/20"
            />
            Show alternates (non-canonical rows)
          </label>
        ) : null}
        {!filters.location_id && !filters.company_id && !filters.region ? (
          <p className="mt-2 text-xs text-field-900/55">
            Showing Eastern Ontario delivery points until a location, company, or region is chosen.
          </p>
        ) : null}
        {metaError ? (
          <p role="status" className="mt-2 text-xs text-field-900/55">
            {metaError}
          </p>
        ) : null}
      </section>

      <section className="mt-4 overflow-hidden rounded-card border border-field-900/10 bg-cream shadow-card">
        <div className="flex items-center justify-between border-b border-field-900/10 px-4 py-3">
          <h2 className="text-sm font-semibold uppercase tracking-[0.12em] text-field-800">Cash bid board</h2>
          {loadingPreview ? (
            <span role="status" className="text-xs text-field-900/60">
              {isSlowLoad ? "Waking the API…" : "Loading…"}
            </span>
          ) : null}
        </div>
        {error && !loadingPreview && !loadingMeta ? (
          <div className="px-4 py-3">
            <FetchErrorNotice message={error} onRetry={retryDashboardLoads} />
          </div>
        ) : null}
        <div className="max-h-[520px] overflow-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="sticky top-0 bg-cream">
              <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/55">
                <th className="px-3 py-2">Company – Town</th>
                <th className="px-3 py-2">Commodity</th>
                <th className="px-3 py-2">Delivery</th>
                <th className="px-3 py-2">Futures month</th>
                <th className="px-3 py-2 text-right">Basis</th>
                <th className="px-3 py-2 text-right">Basis chg</th>
                <th className="px-3 py-2 text-right">Cash/bu</th>
                <th className="px-3 py-2 text-right">Bu chg</th>
                <th className="px-3 py-2 text-right">Cash/MT</th>
                <th className="px-3 py-2 text-right">MT chg</th>
                <th className="px-3 py-2">Captured</th>
              </tr>
            </thead>
            <tbody>
              {loadingPreview && previewRows.length === 0 ? (
                <SkeletonTableRows columns={11} rows={6} />
              ) : previewRows.length === 0 ? (
                <tr>
                  <td colSpan={11} className="px-3 py-8 text-center text-sm text-field-900/55">
                    {error
                      ? "Could not load prices — use Retry above to try again."
                      : "No rows for the selected filters."}
                  </td>
                </tr>
              ) : (
                previewRows.map((row) => (
                  <tr
                    key={row.id}
                    tabIndex={0}
                    aria-selected={selectedRow?.id === row.id}
                    className={`cursor-pointer border-b border-field-900/5 outline-none transition hover:bg-field-50 focus:bg-field-50 ${selectedRow?.id === row.id ? "bg-field-50" : ""}`}
                    onClick={() => setSelectedRowId(row.id)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        setSelectedRowId(row.id);
                      }
                    }}
                  >
                    <td className="px-3 py-2 font-medium text-field-900">
                      {companyTownLabel(row)}
                      {row.source_attribution ? (
                        <span className="block text-xs font-normal text-field-900/45">Source: {row.source_attribution}</span>
                      ) : null}
                    </td>
                    <td className="px-3 py-2">{row.commodity_name}</td>
                    <td className="px-3 py-2">{row.delivery_label || "-"}</td>
                    <td className="px-3 py-2">{row.futures_month || "-"}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{formatSigned(row.basis)}</td>
                    <td className={`px-3 py-2 text-right tabular-nums ${toneForDelta(row.basis_change)}`}>{formatSigned(row.basis_change)}</td>
                    <td className="px-3 py-2 text-right font-semibold tabular-nums text-field-900">{formatCash(row.cash_price_bu, row.currency)}</td>
                    <td className={`px-3 py-2 text-right tabular-nums ${toneForDelta(row.cash_price_bu_change)}`}>{formatSigned(row.cash_price_bu_change)}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{formatCash(row.cash_price_mt, row.currency)}</td>
                    <td className={`px-3 py-2 text-right tabular-nums ${toneForDelta(row.cash_price_mt_change)}`}>{formatSigned(row.cash_price_mt_change)}</td>
                    <td className="px-3 py-2 text-field-900/55">{formatCaptured(row.captured_at)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="mt-4 rounded-card border border-field-900/10 bg-cream p-4 shadow-card sm:p-5">
        <h2 className="text-sm font-semibold uppercase tracking-[0.12em] text-field-800">Top Bids by Delivery Month</h2>
        <p className="mt-1 text-xs text-field-900/55">Best cash bids after filters, grouped by delivery month.</p>
        <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {loadingPreview && monthlyPreview.length === 0 ? (
            <SkeletonCards count={3} />
          ) : monthlyPreview.length === 0 ? (
            <p className="text-sm text-field-900/55">No monthly preview data available.</p>
          ) : (
            monthlyPreview.map((group) => (
              <article key={group.label} className="rounded-md border border-field-900/10 bg-cream p-3">
                <h3 className="text-sm font-semibold">{group.label}</h3>
                <div className="mt-2 space-y-2">
                  {group.rows.map((row) => (
                    <div key={`${group.label}-${row.id}`} className="flex items-start justify-between gap-2 text-xs">
                      <div>
                        <p className="font-medium text-field-900">{companyTownLabel(row)}</p>
                        <p className="text-field-900/60">
                          {row.commodity_name}
                          {row.futures_month ? ` | Futures: ${row.futures_month}` : ""}
                          {row.source_attribution ? ` · Source: ${row.source_attribution}` : ""}
                        </p>
                      </div>
                      <div className="text-right">
                        <p className="font-semibold tabular-nums">{formatCash(row.cash_price_bu, row.currency)}</p>
                        <p className="text-field-900/60">basis {formatSigned(row.basis)}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </article>
            ))
          )}
        </div>
      </section>

      <section className="mt-4 rounded-card border border-field-900/10 bg-cream p-4 shadow-card sm:p-5">
        <h2 className="text-sm font-semibold uppercase tracking-[0.12em] text-field-800">Selected Bid Actions</h2>
        {!selectedRow ? (
          <p className="mt-2 text-sm text-field-900/55">Pick a row from the cash bid board to create watchlists and alerts.</p>
        ) : (
          <div className="mt-3 grid gap-4 lg:grid-cols-2">
            <article className="rounded-md border border-field-900/10 bg-cream p-3 text-sm">
              <p className="font-semibold text-field-900">{companyTownLabel(selectedRow)}</p>
              <p className="text-field-900/60">
                {selectedRow.commodity_name}
                {selectedRow.source_attribution ? ` · Source: ${selectedRow.source_attribution}` : ""}
              </p>
                <p className="mt-1 text-field-900/60">Delivery: {selectedRow.delivery_label || "-"}</p>
                <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
                  <p>Cash/bu: <span className="font-semibold">{formatCash(selectedRow.cash_price_bu, selectedRow.currency)}</span></p>
                  <p>Basis: <span className="font-semibold">{formatSigned(selectedRow.basis)}</span></p>
                  <p>Futures month: <span className="font-semibold">{selectedRow.futures_month || "-"}</span></p>
                  <p>Captured: <span className="font-semibold">{formatCaptured(selectedRow.captured_at)}</span></p>
                </div>
              </article>

            <div className="space-y-3">
              <div className="rounded-md border border-field-900/10 bg-cream p-3">
                <h3 className="text-sm font-medium">Add to watchlist</h3>
                <div className="mt-2 flex gap-2">
                  <input
                    aria-label="Watchlist name"
                    value={watchlistName}
                    onChange={(event) => setWatchlistName(event.target.value)}
                    placeholder="Watchlist name"
                    className="w-full rounded-md border border-field-900/15 px-3 py-2 text-sm"
                  />
                  <button
                    type="button"
                    disabled={submitting || !watchlistName.trim()}
                    onClick={async () => {
                      if (!selectedRow) return;
                      setSubmitting(true);
                      setActionError("");
                      setActionMessage("");
                      try {
                        const params = new URLSearchParams({
                          name: watchlistName.trim(),
                          location: selectedRow.location,
                          commodity_name: selectedRow.commodity_name,
                          source_name: selectedRow.company_name || "",
                        });
                        const res = await fetchResilient(`${API_BASE}/api/watchlists?${params.toString()}`, {
                          method: "POST",
                          headers,
                          retries: 0,
                        });
                        if (!res.ok) throw new Error(await readFailure(res));
                        const createdWatchlist = await res.json();
                        const createdId = String(createdWatchlist?.id || "");
                        const resolvedId = (await loadWatchlists(createdId || undefined)) || createdId;
                        if (resolvedId) {
                          await runWatchlistPreviewFor(resolvedId);
                        }
                        setActionMessage(`Watchlist created: ${watchlistName.trim()}`);
                      } catch (err) {
                        setActionError(err instanceof Error ? err.message : String(err));
                      } finally {
                        setSubmitting(false);
                      }
                    }}
                    className="rounded-md border border-field-900 bg-field-900 px-3 py-2 text-sm text-cream disabled:opacity-60"
                  >
                    Save
                  </button>
                </div>
              </div>

              <div className="rounded-md border border-field-900/10 bg-cream p-3">
                <h3 className="text-sm font-medium">Create alert rule from this bid</h3>
                {!canManageAlerts ? (
                  <p className="mt-2 text-xs text-field-900/55">Admin role required to create alert rules.</p>
                ) : (
                  <div className="mt-2 grid gap-2 md:grid-cols-[1fr_1fr_1fr_auto]">
                    <select
                      aria-label="Alert metric"
                      value={alertMetric}
                      onChange={(event) => {
                        const metric = event.target.value as "cash_price_bu" | "basis";
                        setAlertMetric(metric);
                        const base = metric === "cash_price_bu" ? selectedRow.cash_price_bu : selectedRow.basis;
                        setAlertThreshold(base == null ? "" : base.toFixed(2));
                      }}
                      className="rounded-md border border-field-900/15 px-2 py-2 text-sm"
                    >
                      <option value="cash_price_bu">Cash/Bu</option>
                      <option value="basis">Basis</option>
                    </select>
                    <select
                      aria-label="Alert comparison operator"
                      value={alertOperator}
                      onChange={(event) => setAlertOperator(event.target.value)}
                      className="rounded-md border border-field-900/15 px-2 py-2 text-sm"
                    >
                      <option value=">=">&gt;=</option>
                      <option value=">">&gt;</option>
                      <option value="<=">&lt;=</option>
                      <option value="<">&lt;</option>
                    </select>
                    <input
                      type="number"
                      aria-label="Alert threshold"
                      step="0.01"
                      value={alertThreshold}
                      onChange={(event) => setAlertThreshold(event.target.value)}
                      placeholder="Threshold"
                      className="rounded-md border border-field-900/15 px-2 py-2 text-sm"
                    />
                    <button
                      type="button"
                      disabled={submitting || !alertThreshold.trim()}
                      onClick={async () => {
                        if (!selectedRow) return;
                        setSubmitting(true);
                        setActionError("");
                        setActionMessage("");
                        try {
                          const params = new URLSearchParams({
                            rule_type: alertMetric,
                            threshold_value: Number(alertThreshold).toString(),
                            comparison_operator: alertOperator,
                            location: selectedRow.location,
                          });
                          const res = await fetchResilient(`${API_BASE}/api/alerts/rules?${params.toString()}`, {
                            method: "POST",
                            headers,
                            retries: 0,
                          });
                          if (!res.ok) throw new Error(await readFailure(res));
                          setActionMessage(`Alert rule created: ${alertMetric} ${alertOperator} ${alertThreshold}`);
                        } catch (err) {
                          setActionError(err instanceof Error ? err.message : String(err));
                        } finally {
                          setSubmitting(false);
                        }
                      }}
                      className="rounded-md border border-field-900 bg-field-900 px-3 py-2 text-sm text-cream disabled:opacity-60"
                    >
                      Create
                    </button>
                  </div>
                )}
              </div>

              {actionMessage ? <p className="text-xs text-field-700">{actionMessage}</p> : null}
              {actionError ? <p className="text-xs text-rose-700">{actionError}</p> : null}
            </div>
          </div>
        )}
      </section>

      <section className="mt-4 rounded-card border border-field-900/10 bg-cream p-4 shadow-card sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-[0.12em] text-field-800">Watchlist Run-Now Preview</h2>
            <p className="mt-1 text-xs text-field-900/55">Run a saved watchlist and preview matching current bids.</p>
          </div>
          <div className="flex items-center gap-2">
            <select
              aria-label="Watchlist"
              value={selectedWatchlistId}
              onChange={(event) => setSelectedWatchlistId(event.target.value)}
              className="rounded-md border border-field-900/15 bg-cream px-3 py-2 text-sm"
            >
              <option value="">Select watchlist</option>
              {watchlists.map((watchlist) => (
                <option key={watchlist.id} value={watchlist.id}>
                  {watchlist.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={runWatchlistPreview}
              disabled={watchlistPreviewLoading || !selectedWatchlistId}
              className="rounded-md border border-field-900 bg-field-900 px-3 py-2 text-sm text-cream disabled:opacity-60"
            >
              {watchlistPreviewLoading ? "Running..." : "Run now"}
            </button>
          </div>
        </div>

        {watchlistSlow ? <WakingApiNotice className="mt-3" /> : null}
        {watchlistPreviewError && !watchlistPreviewLoading ? (
          <FetchErrorNotice
            className="mt-3"
            message={watchlistPreviewError}
            onRetry={() => void runWatchlistPreview()}
          />
        ) : null}

        <div className="mt-3 max-h-[320px] overflow-auto rounded-md border border-field-900/10 bg-cream">
          <table className="min-w-full text-left text-sm">
            <thead className="sticky top-0 bg-cream">
              <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/55">
                <th className="px-3 py-2">Company – Town</th>
                <th className="px-3 py-2">Commodity</th>
                <th className="px-3 py-2">Delivery</th>
                <th className="px-3 py-2">Futures month</th>
                <th className="px-3 py-2 text-right">Cash/bu</th>
                <th className="px-3 py-2 text-right">Basis</th>
              </tr>
            </thead>
            <tbody>
              {watchlistPreviewLoading && watchlistPreviewRows.length === 0 ? (
                <SkeletonTableRows columns={6} rows={3} />
              ) : watchlistPreviewRows.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-3 py-6 text-center text-sm text-field-900/55">
                    {selectedWatchlistId ? "No rows for selected watchlist." : "Select a watchlist and click Run now."}
                  </td>
                </tr>
              ) : (
                watchlistPreviewRows.map((row) => (
                  <tr key={`watchlist-preview-${row.id}`} className="border-b border-field-900/5">
                    <td className="px-3 py-2 font-medium text-field-900">{companyTownLabel(row)}</td>
                    <td className="px-3 py-2">{row.commodity_name}</td>
                    <td className="px-3 py-2">{row.delivery_label || "-"}</td>
                    <td className="px-3 py-2">{row.futures_month || "-"}</td>
                    <td className="px-3 py-2 text-right font-semibold tabular-nums">{formatCash(row.cash_price_bu, row.currency)}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{formatSigned(row.basis)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="mt-4 rounded-card border border-field-900/10 bg-cream p-4 shadow-card sm:p-5">
        <h2 className="text-sm font-semibold uppercase tracking-[0.12em] text-field-800">Top Basis Movers</h2>
        <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {loadingPreview && movers.length === 0 ? (
            <SkeletonCards count={4} />
          ) : movers.length === 0 ? (
            <p className="text-sm text-field-900/55">No mover data available for the current filters.</p>
          ) : (
            movers.map((mover) => (
              <article key={mover.id} className="rounded-md border border-field-900/10 bg-cream p-3">
                <p className="text-sm font-semibold text-field-900">{companyTownLabel(mover)}</p>
                <p className="text-xs text-field-900/60">
                  {mover.commodity_name}
                  {mover.source_attribution ? ` · Source: ${mover.source_attribution}` : ""}
                </p>
                <p className={`mt-2 text-lg font-bold tabular-nums ${toneForDelta(mover.basis_change)}`}>
                  Basis {formatSigned(mover.basis_change)}
                </p>
                <p className={`text-xs tabular-nums ${toneForDelta(mover.cash_price_bu_change)}`}>
                  Cash/bu {formatSigned(mover.cash_price_bu_change)}
                  {mover.currency ? ` ${mover.currency}` : ""}
                </p>
              </article>
            ))
          )}
        </div>
      </section>

      <OpenAlertsPanel />

      {(loadingMeta || loadingPreview) && !error ? (
        <p className="mt-3 text-xs text-field-900/60">
          Last successful ingestion:{" "}
          {sla?.last_successful_ingestion_run?.started_at
            ? new Date(sla.last_successful_ingestion_run.started_at).toLocaleString()
            : "-"}
        </p>
      ) : null}
    </main>
  );
}

function StatusBadge({ summary }: { summary: SlaSummary | null }) {
  if (!summary || summary.active_sources === 0) {
    return <span className="rounded-md border border-field-900/15 bg-cream px-2 py-1">No sources</span>;
  }
  const healthy = summary.failing_sources === 0 && summary.fresh_sources === summary.active_sources;
  const tone = healthy ? "border-field-700/20 bg-field-50 text-field-700" : "border-brass/20 bg-wheat/25 text-field-900";
  return (
    <span className={`rounded-md border px-2 py-1 ${tone}`}>
      Fresh {summary.fresh_sources}/{summary.active_sources} | Fail {summary.failing_sources}
    </span>
  );
}

function normalizeFacetValues(values: unknown): string[] {
  if (!Array.isArray(values)) {
    return [];
  }
  const unique = new Map<string, string>();
  for (const raw of values) {
    if (typeof raw !== "string") {
      continue;
    }
    const cleaned = raw.trim().replace(/\s+/g, " ");
    if (!cleaned || cleaned.toLowerCase() === "nan") {
      continue;
    }
    const key = cleaned.toLowerCase();
    if (!unique.has(key)) {
      unique.set(key, cleaned);
    }
  }
  return Array.from(unique.values()).sort((a, b) => a.localeCompare(b));
}

function sortPreviewRowsForDisplay(rows: PreviewRow[]): PreviewRow[] {
  return [...rows].sort((a, b) => {
    const locationCompare = compareString(a.location, b.location);
    if (locationCompare !== 0) return locationCompare;
    const commodityCompare = compareCommodityForDisplay(a.commodity_name, b.commodity_name);
    if (commodityCompare !== 0) return commodityCompare;
    const companyCompare = compareString(a.company_name ?? "", b.company_name ?? "");
    if (companyCompare !== 0) return companyCompare;
    const deliveryCompare = compareMonthLabel(a.delivery_label, b.delivery_label);
    if (deliveryCompare !== 0) return deliveryCompare;
    const futuresCompare = compareMonthLabel(a.futures_month, b.futures_month);
    if (futuresCompare !== 0) return futuresCompare;
    return compareString(a.id, b.id);
  });
}

function compareCommodityForDisplay(a: string, b: string): number {
  const rankDiff = commodityDisplayRank(a) - commodityDisplayRank(b);
  if (rankDiff !== 0) return rankDiff;
  return compareString(a, b);
}

function commodityDisplayRank(value: string | null | undefined): number {
  const normalized = normalizeTextForCommodity(value);
  if (!normalized) return 99;
  if (normalized === "corn") return 1;
  if (normalized === "soybeans" || normalized === "soybean") return 2;
  if (normalized.includes("srw")) return 3;
  if (normalized.includes("hrw")) return 4;
  if (normalized.includes("hrs")) return 5;
  if (normalized.includes("wheat")) return 6;
  return 99;
}

function normalizeTextForCommodity(value: string | null | undefined): string {
  return (value || "").trim().toLowerCase();
}

function compareString(a: string, b: string): number {
  return a.localeCompare(b, undefined, { sensitivity: "base" });
}

function compareMonthLabel(a: string | null, b: string | null): number {
  const aKey = monthSortKey(a);
  const bKey = monthSortKey(b);
  if (aKey == null && bKey == null) return 0;
  if (aKey == null) return 1;
  if (bKey == null) return -1;
  return aKey - bKey;
}

function monthSortKey(value: string | null): number | null {
  if (!value) return null;
  const label = value.trim();
  if (!label) return null;
  const monthMap: Record<string, number> = {
    jan: 1,
    january: 1,
    feb: 2,
    february: 2,
    mar: 3,
    march: 3,
    apr: 4,
    april: 4,
    may: 5,
    jun: 6,
    june: 6,
    jul: 7,
    july: 7,
    aug: 8,
    august: 8,
    sep: 9,
    sept: 9,
    september: 9,
    oct: 10,
    october: 10,
    nov: 11,
    november: 11,
    dec: 12,
    december: 12,
  };
  const normalized = label.toLowerCase();

  // Handle season labels often used in bids (example: "Harvest 26 Farm").
  const harvestMatch = normalized.match(/\bharvest\b[^0-9]*(\d{2,4})?/);
  if (harvestMatch) {
    const year = parseYearToken(harvestMatch[1]);
    if (year != null) return year * 12 + 10; // Oct as harvest proxy month
  }

  // Handle futures contract codes (e.g. ZCN26, ZSX27).
  const futuresCodeMatch = normalized.match(/\b([fghjkmnquvxz])(?:c|s|w)?(\d{1,2})\b/);
  if (futuresCodeMatch) {
    const codeMonthMap: Record<string, number> = {
      f: 1,
      g: 2,
      h: 3,
      j: 4,
      k: 5,
      m: 6,
      n: 7,
      q: 8,
      u: 9,
      v: 10,
      x: 11,
      z: 12,
    };
    const month = codeMonthMap[futuresCodeMatch[1]];
    const year = parseYearToken(futuresCodeMatch[2]);
    if (month && year != null) return year * 12 + month;
  }

  const match = normalized.match(
    /\b(jan|january|feb|february|mar|march|apr|april|may|jun|june|jul|july|aug|august|sep|sept|september|oct|october|nov|november|dec|december)\b[^0-9]*(\d{2,4})?/
  );
  if (!match) return null;
  const month = monthMap[match[1]];
  if (!month) return null;
  const year = parseYearToken(match[2]) ?? 0;
  return year * 12 + month;
}

function parseYearToken(token?: string): number | null {
  if (!token) return null;
  const rawYear = Number.parseInt(token, 10);
  if (Number.isNaN(rawYear)) return null;
  if (rawYear < 100) return 2000 + rawYear;
  return rawYear;
}

function normalizeLocationForEasternOntarioFilter(value: string | null | undefined): string {
  const raw = (value || "").trim().replace(/\s+/g, " ");
  if (!raw) return "";
  let normalized = raw.replace(/^LAC\s*-\s*/i, "").trim();
  normalized = normalized.replace(/^Ingredion\s+/i, "").trim();
  normalized = normalized.replace(/\s+\([^)]*\)\s*$/, "").trim();
  normalized = normalized.replace(/\s+(corn|soybeans?|wheat|hrw new crop wheat|hrw old crop wheat)$/i, "").trim();
  normalized = normalized.replace(/\s+(transfer|ethanol|elevator)$/i, "").trim();
  return normalized.toLowerCase();
}

function isEasternOntarioLocation(location: string | null | undefined): boolean {
  const key = normalizeLocationForEasternOntarioFilter(location);
  return !!key && EASTERN_ONTARIO_LOCATIONS.has(key);
}

function buildMarketQuery(filters: FilterState, selectedLocationName?: string) {
  const params = new URLSearchParams();
  if (filters.commodity) params.set("commodity", filters.commodity);
  if (selectedLocationName) {
    params.set("location", selectedLocationName);
  } else if (filters.location_id) {
    params.set("location_id", filters.location_id);
  }
  if (filters.company_id) params.set("company_id", filters.company_id);
  if (filters.region) params.set("region", filters.region);
  if (filters.captured_date) params.set("captured_date", filters.captured_date);
  if (filters.sort) params.set("sort", filters.sort);
  if (filters.include_non_canonical) params.set("include_non_canonical", "true");
  const query = params.toString();
  return query ? `?${query}` : "";
}

function appendQueryParam(query: string, key: string, value: string): string {
  const params = new URLSearchParams(query.startsWith("?") ? query.slice(1) : query);
  params.set(key, value);
  const next = params.toString();
  return next ? `?${next}` : "";
}

async function readFailure(res: Response): Promise<string> {
  return readApiFailure(res);
}

function toneForDelta(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value) || value === 0) return "text-field-900/70";
  return value > 0 ? "text-field-700" : "text-rose-700";
}

function formatNumber(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "-";
  return value.toFixed(2);
}

function formatSigned(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "-";
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}`;
}

function companyTownLabel(row: {
  company_name?: string | null;
  location: string;
}): string {
  const label = buyerLocationLabel({
    company_name: row.company_name,
    location: row.location,
  }).replace(" · ", " – ");
  return label || row.location;
}

function formatCash(
  value: number | null | undefined,
  currency?: string | null
): string {
  if (value == null || Number.isNaN(value)) return "-";
  const code = (currency ?? "").trim().toUpperCase();
  return code ? `$${value.toFixed(2)} ${code}` : `$${value.toFixed(2)}`;
}

function formatCaptured(value: string | null | undefined): string {
  if (!value) return "-";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString("en-CA", {
    timeZone: "America/Toronto",
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}
