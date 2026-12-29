"use client";

import { useMemo, useState } from "react";
import ConfirmDropdownInput from "../_components/confirm-dropdown-input";
import {
  countSourceStatuses,
  filterAndSortSources,
  formatParseRate,
  formatTorontoDateTime,
  parseRatePercent,
  relativeAge,
  SOURCE_STATUSES,
  type SourceHealthRow,
  type SourceHealthSort,
  type SourceStatus,
} from "./source-health-data";

const STATUS_META: Record<
  SourceStatus,
  { label: string; description: string; pill: string; dot: string; ring: string }
> = {
  live: {
    label: "Live",
    description: "Latest run completed inside its freshness window.",
    pill: "border-field-700/20 bg-field-50 text-field-700",
    dot: "bg-field-600",
    ring: "border-field-700/40 bg-field-50 text-field-900",
  },
  stale: {
    label: "Stale",
    description: "Last success is older than the source freshness window.",
    pill: "border-brass/25 bg-wheat/15 text-field-900",
    dot: "bg-brass",
    ring: "border-brass/40 bg-wheat/15 text-field-900",
  },
  broken: {
    label: "Broken",
    description: "Latest completed ingestion run failed.",
    pill: "border-rose-700/25 bg-rose-50 text-rose-950",
    dot: "bg-rose-600",
    ring: "border-rose-700/40 bg-rose-50 text-rose-950",
  },
  unknown: {
    label: "Unknown",
    description: "No completed run or snapshot is recorded yet.",
    pill: "border-ink/15 bg-paper text-ink/70",
    dot: "bg-ink/35",
    ring: "border-ink/25 bg-paper text-ink",
  },
};

const PAGE_SIZE = 50;

function StatusPill({ status }: { status: SourceStatus }) {
  const meta = STATUS_META[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-bold ${meta.pill}`}
    >
      <span aria-hidden="true" className={`h-2 w-2 rounded-full ${meta.dot}`} />
      {meta.label}
    </span>
  );
}

function ParseRate({ row }: { row: SourceHealthRow }) {
  const pct = parseRatePercent(row.parseSuccessRate);
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-xs font-semibold uppercase tracking-wide text-ink/45">
          Parse success
        </span>
        <span className="font-semibold tabular-nums text-field-900">
          {formatParseRate(row.parseSuccessRate)}
        </span>
      </div>
      <div
        aria-hidden="true"
        className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-field-900/10"
      >
        {pct == null ? null : (
          <div
            className={`h-full rounded-full ${pct >= 90 ? "bg-field-600" : pct >= 50 ? "bg-brass" : "bg-rose-600"}`}
            style={{ width: `${pct}%` }}
          />
        )}
      </div>
    </div>
  );
}

function SourceCard({ row }: { row: SourceHealthRow }) {
  const hasDetails = Boolean(row.note || row.lastError);
  return (
    <article className="rounded-card border border-field-900/10 bg-cream p-4 shadow-card sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="break-words font-sans text-lg font-bold tracking-tight text-field-900">
            {row.name}
          </h3>
          {row.url && row.host ? (
            <a
              href={row.url}
              target="_blank"
              rel="noreferrer"
              className="mt-0.5 inline-block break-all text-sm font-medium text-field-700 underline-offset-4 hover:underline"
            >
              {row.host} ↗
            </a>
          ) : (
            <p className="mt-0.5 text-sm text-ink/45">No public source URL recorded</p>
          )}
        </div>
        <StatusPill status={row.status} />
      </div>

      <dl className="mt-4 grid gap-4 sm:grid-cols-3">
        <div>
          <dt className="text-xs font-semibold uppercase tracking-wide text-ink/45">
            Last fetch
          </dt>
          <dd className="mt-1 font-semibold text-field-900">
            {relativeAge(row.lastFetchAt)}
          </dd>
          <dd className="mt-0.5 text-xs leading-5 text-ink/55">
            {formatTorontoDateTime(row.lastFetchAt)}
          </dd>
        </div>
        <div>
          <ParseRate row={row} />
        </div>
        <div>
          <dt className="text-xs font-semibold uppercase tracking-wide text-ink/45">
            Consecutive failures
          </dt>
          <dd
            className={`mt-1 text-xl font-bold tabular-nums ${
              (row.consecutiveFailures ?? 0) > 0 ? "text-rose-800" : "text-field-900"
            }`}
          >
            {row.consecutiveFailures ?? "—"}
          </dd>
        </div>
      </dl>

      {hasDetails ? (
        <details className="group mt-4 rounded-xl border border-field-900/10 bg-field-50/70 px-3.5 py-2.5">
          <summary className="cursor-pointer list-none text-sm font-semibold text-field-800 marker:hidden">
            Why this status?
            <span aria-hidden="true" className="float-right transition group-open:rotate-180">
              ⌄
            </span>
          </summary>
          <div className="mt-2 space-y-2 border-t border-field-900/10 pt-2 text-sm leading-6 text-ink/70">
            {row.note ? <p>{row.note}</p> : null}
            {row.lastError ? (
              <p className="break-words rounded-lg bg-cream px-3 py-2 font-mono text-xs leading-5 text-rose-950">
                {row.lastError}
              </p>
            ) : null}
          </div>
        </details>
      ) : null}
    </article>
  );
}

export default function SourceHealthClient({ rows }: { rows: SourceHealthRow[] }) {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<SourceStatus | "all">("all");
  const [errorsOnly, setErrorsOnly] = useState(false);
  const [sort, setSort] = useState<SourceHealthSort>("attention");
  const [visible, setVisible] = useState(PAGE_SIZE);
  const counts = useMemo(() => countSourceStatuses(rows), [rows]);
  const filtered = useMemo(
    () => filterAndSortSources(rows, { query, status, errorsOnly, sort }),
    [rows, query, status, errorsOnly, sort],
  );
  const shown = filtered.slice(0, visible);
  const hasFilters = Boolean(query.trim()) || status !== "all" || errorsOnly;

  const resetVisible = () => setVisible(PAGE_SIZE);
  const clearFilters = () => {
    setQuery("");
    setStatus("all");
    setErrorsOnly(false);
    resetVisible();
  };

  return (
    <section aria-labelledby="source-directory-heading" className="mt-10">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="gb-eyebrow">Directory</p>
          <h2
            id="source-directory-heading"
            className="mt-1 font-serif text-3xl tracking-tight text-field-900"
          >
            Every tracked source
          </h2>
        </div>
        <p aria-live="polite" className="text-sm font-medium text-ink/60">
          Showing {shown.length} of {filtered.length}
          {filtered.length !== rows.length ? ` filtered from ${rows.length}` : ""} sources
        </p>
      </div>

      <div className="mt-5 rounded-card border border-field-900/10 bg-cream p-4 shadow-card sm:p-5">
        <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_220px_auto] lg:items-end">
          <label className="block">
            <span className="text-xs font-bold uppercase tracking-wide text-ink/50">
              Search sources
            </span>
            <span className="mt-1.5 block">
              <ConfirmDropdownInput
                value={query}
                onChange={(v) => {
                  setQuery(v);
                  resetVisible();
                }}
                placeholder="Company, board host, status, or error…"
                ariaLabel="Search sources"
                places={false}
                extraSuggestions={[...new Set(rows.map((r) => r.name))].map((name) => ({
                  label: name,
                  detail: "Source — tap to filter",
                }))}
                className="w-full rounded-xl border border-field-900/15 bg-paper px-4 py-3 text-base text-ink outline-none transition placeholder:text-ink/35 focus:border-field-600 focus:bg-cream"
              />
            </span>
          </label>
          <label className="block">
            <span className="text-xs font-bold uppercase tracking-wide text-ink/50">
              Sort by
            </span>
            <select
              value={sort}
              onChange={(event) => {
                setSort(event.target.value as SourceHealthSort);
                resetVisible();
              }}
              className="mt-1.5 w-full rounded-xl border border-field-900/15 bg-paper px-3 py-3 text-base text-ink outline-none focus:border-field-600 focus:bg-cream"
            >
              <option value="attention">Needs attention first</option>
              <option value="name">Name A–Z</option>
              <option value="newest">Newest fetch</option>
              <option value="oldest">Oldest fetch</option>
              <option value="parse">Lowest parse success</option>
              <option value="failures">Most failures</option>
            </select>
          </label>
          <label className="flex min-h-[3rem] cursor-pointer items-center gap-2.5 rounded-xl border border-field-900/15 bg-paper px-4 py-3 text-sm font-semibold text-field-900">
            <input
              type="checkbox"
              checked={errorsOnly}
              onChange={(event) => {
                setErrorsOnly(event.target.checked);
                resetVisible();
              }}
              className="h-4 w-4 accent-field-700"
            />
            Errors only
          </label>
        </div>

        <div className="mt-4 flex flex-wrap gap-2" aria-label="Filter by status">
          <button
            type="button"
            aria-pressed={status === "all"}
            onClick={() => {
              setStatus("all");
              resetVisible();
            }}
            className={`rounded-full border px-3.5 py-2 text-sm font-bold transition ${
              status === "all"
                ? "border-field-900 bg-field-900 text-cream"
                : "border-field-900/15 bg-cream text-field-900 hover:border-field-700"
            }`}
          >
            All · {counts.total}
          </button>
          {SOURCE_STATUSES.map((item) => (
            <button
              key={item}
              type="button"
              aria-pressed={status === item}
              title={STATUS_META[item].description}
              onClick={() => {
                setStatus(status === item ? "all" : item);
                resetVisible();
              }}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-sm font-bold transition ${
                status === item
                  ? STATUS_META[item].ring
                  : "border-field-900/15 bg-cream text-field-900 hover:border-field-700"
              }`}
            >
              <span aria-hidden="true" className={`h-2 w-2 rounded-full ${STATUS_META[item].dot}`} />
              {STATUS_META[item].label} · {counts[item]}
            </button>
          ))}
          {hasFilters ? (
            <button
              type="button"
              onClick={clearFilters}
              className="rounded-full px-3.5 py-2 text-sm font-bold text-field-700 underline-offset-4 hover:underline"
            >
              Clear filters
            </button>
          ) : null}
        </div>
      </div>

      {shown.length ? (
        <div className="mt-5 grid gap-4 xl:grid-cols-2">
          {shown.map((row) => (
            <SourceCard key={row.id} row={row} />
          ))}
        </div>
      ) : (
        <div className="mt-5 rounded-card border border-dashed border-field-900/20 bg-cream px-5 py-10 text-center shadow-card">
          <h3 className="font-serif text-2xl text-field-900">No sources match</h3>
          <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-ink/60">
            Try a shorter search or clear the status and error filters. Nothing is hidden
            beyond the filters you selected.
          </p>
          <button type="button" onClick={clearFilters} className="gb-btn-secondary mt-5">
            Clear filters
          </button>
        </div>
      )}

      {visible < filtered.length ? (
        <div className="mt-6 text-center">
          <button
            type="button"
            onClick={() => setVisible((current) => current + PAGE_SIZE)}
            className="gb-btn-primary"
          >
            Show {Math.min(PAGE_SIZE, filtered.length - visible)} more sources
          </button>
          <p className="mt-2 text-xs text-ink/50">
            {filtered.length - visible} remaining in this view
          </p>
        </div>
      ) : null}
    </section>
  );
}
