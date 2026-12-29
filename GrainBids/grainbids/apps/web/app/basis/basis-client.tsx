"use client";

import { useMemo, useState } from "react";
import BasisHistoryChart from "../_components/basis-history-chart";
import CompanyTown from "../_components/company-town";
import ConfirmDropdownInput from "../_components/confirm-dropdown-input";
import {
  filterBasisRows,
  formatBasis,
  formatDate,
  formatMoney,
  type BasisBoardRow,
  type BasisCurrencyGroup,
  type ChartSeries,
} from "../_components/basis-history";

type SortMode = "basis" | "cash" | "company";

function rowKey(row: BasisBoardRow): string {
  return [
    row.id ?? row.label,
    row.currencyLabel,
    row.deliveryGroup,
    row.futuresGroup ?? "",
    row.quote_date ?? "",
  ].join("|");
}

function deliveryLine(row: BasisBoardRow): string {
  const delivery =
    row.deliveryGroup === "Delivery month on board"
      ? row.deliveryGroup
      : `${row.deliveryGroup} delivery`;
  return row.futuresGroup ? `${delivery} | Futures: ${row.futuresGroup}` : delivery;
}

export function BasisBoardClient({
  groups,
  commodity,
}: {
  groups: BasisCurrencyGroup[];
  commodity: string;
}) {
  const [query, setQuery] = useState("");
  const [delivery, setDelivery] = useState("");
  const [sort, setSort] = useState<SortMode>("basis");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  const deliveryOptions = useMemo(
    () =>
      [...new Set(groups.flatMap((group) => group.rows.map((row) => row.deliveryGroup)))].sort(
        (a, b) => a.localeCompare(b),
      ),
    [groups],
  );

  const rankByKey = useMemo(() => {
    const ranks = new Map<string, number>();
    for (const group of groups) {
      group.rows.forEach((row, index) => ranks.set(rowKey(row), index + 1));
    }
    return ranks;
  }, [groups]);

  const filteredGroups = groups.map((group) => ({
    ...group,
    visibleRows: filterBasisRows(group.rows, { query, delivery, sort }),
  }));
  const visibleCount = filteredGroups.reduce(
    (total, group) => total + group.visibleRows.length,
    0,
  );

  function toggleExpanded(currency: string) {
    setExpanded((previous) => {
      const next = new Set(previous);
      if (next.has(currency)) next.delete(currency);
      else next.add(currency);
      return next;
    });
  }

  return (
    <div>
      <div className="grid gap-3 rounded-card border border-field-900/10 bg-cream p-4 shadow-card sm:grid-cols-[minmax(0,1fr)_220px_190px] sm:p-5">
        <label className="block">
          <span className="text-sm font-semibold text-field-900">Search company or town</span>
          <span className="mt-1.5 block">
            <ConfirmDropdownInput
              value={query}
              onChange={setQuery}
              placeholder={`Search ${commodity.toLowerCase()} basis…`}
              ariaLabel="Search company or town"
              className="min-h-[2.75rem] w-full rounded-xl border border-field-900/15 bg-cream/60 px-3 py-2 text-sm outline-none transition focus:border-field-700 focus:bg-cream focus:ring-2 focus:ring-field-100"
              extraSuggestions={[...new Set(groups.flatMap((g) => g.rows.map((r) => r.label)))].map(
                (label) => ({ label, detail: "Company – Town — tap to filter" })
              )}
            />
          </span>
        </label>
        <label className="block">
          <span className="text-sm font-semibold text-field-900">Delivery month</span>
          <select
            value={delivery}
            onChange={(event) => setDelivery(event.target.value)}
            className="mt-1.5 min-h-[2.75rem] w-full rounded-xl border border-field-900/15 bg-cream/60 px-3 py-2 text-sm outline-none transition focus:border-field-700 focus:bg-cream focus:ring-2 focus:ring-field-100"
          >
            <option value="">All delivery months</option>
            {deliveryOptions.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="text-sm font-semibold text-field-900">Sort by</span>
          <select
            value={sort}
            onChange={(event) => setSort(event.target.value as SortMode)}
            className="mt-1.5 min-h-[2.75rem] w-full rounded-xl border border-field-900/15 bg-cream/60 px-3 py-2 text-sm outline-none transition focus:border-field-700 focus:bg-cream focus:ring-2 focus:ring-field-100"
          >
            <option value="basis">Strongest basis</option>
            <option value="cash">Highest cash price</option>
            <option value="company">Company – Town</option>
          </select>
        </label>
      </div>

      <p className="mt-3 text-sm text-field-900/55" role="status">
        {visibleCount} real {commodity.toLowerCase()} bid{visibleCount === 1 ? "" : "s"} shown.
        CAD and USD are ranked separately and never converted or blended.
      </p>

      {visibleCount === 0 ? (
        <div className="mt-5 rounded-card border border-field-900/10 bg-cream p-6 text-sm leading-6 text-field-900/65 shadow-card">
          No Company – Town bids match those filters. Clear the search or choose another
          delivery month — no average or placeholder row is substituted.
        </div>
      ) : null}

      <div className="mt-5 grid items-start gap-5 xl:grid-cols-2">
        {filteredGroups.map((group) => {
          if (group.visibleRows.length === 0) return null;
          const isExpanded = expanded.has(group.currency);
          const shown = isExpanded ? group.visibleRows : group.visibleRows.slice(0, 12);
          return (
            <section
              key={group.currency}
              className="overflow-hidden rounded-card border border-field-900/10 bg-cream shadow-card"
              aria-label={`${group.currency} basis board`}
            >
              <div className="bg-field-900 px-5 py-4 text-cream sm:px-6">
                <div className="flex flex-wrap items-end justify-between gap-3">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">
                      {group.currency} board
                    </p>
                    <h2 className="mt-1 font-serif text-2xl tracking-tight">
                      {commodity} basis
                    </h2>
                  </div>
                  <div className="text-right">
                    <p className="text-xs uppercase tracking-wide text-cream/60">Median basis</p>
                    <p className="text-xl font-bold tabular-nums">
                      {formatBasis(group.medianBasis, group.currency)}
                    </p>
                  </div>
                </div>
                <p className="mt-3 text-sm text-cream/75">
                  {group.rows.length} bids · {group.companies} companies · {group.towns} delivery
                  points
                  {group.latestQuote ? ` · latest quote ${formatDate(group.latestQuote)}` : ""}
                </p>
              </div>

              <ol className="divide-y divide-field-900/5">
                {shown.map((row) => {
                  const rank = rankByKey.get(rowKey(row));
                  const status = row.source_status?.status;
                  return (
                    <li key={rowKey(row)} className={rank === 1 ? "bg-field-50" : "bg-cream"}>
                      <div className="grid grid-cols-[2.25rem_minmax(0,1fr)_auto] items-center gap-3 px-4 py-3.5 sm:px-6">
                        <span
                          aria-label={rank ? `Rank ${rank} in ${group.currency}` : undefined}
                          className={`flex h-8 w-8 items-center justify-center rounded-full text-xs font-bold tabular-nums ${
                            rank === 1
                              ? "bg-wheat text-field-900"
                              : "bg-field-50 text-field-700"
                          }`}
                        >
                          {rank ?? "—"}
                        </span>
                        <div className="min-w-0">
                          <CompanyTown label={row.label} />
                          <p className="mt-0.5 text-xs leading-5 text-field-900/55">
                            {[row.state_province, row.country].filter(Boolean).join(", ")}
                            {row.state_province || row.country ? " · " : ""}
                            {deliveryLine(row)}
                            {row.quote_date ? ` · ${formatDate(row.quote_date)}` : ""}
                          </p>
                          {status && status !== "healthy" ? (
                            <p className="mt-1 text-xs font-semibold text-field-900">
                              Source status: {status}
                            </p>
                          ) : null}
                        </div>
                        <div className="text-right">
                          <p
                            className={`text-lg font-bold tabular-nums leading-tight sm:text-xl ${
                              (row.basis ?? 0) >= 0 ? "text-field-800" : "text-field-900/70"
                            }`}
                          >
                            {formatBasis(row.basis, row.currencyLabel)}
                          </p>
                          <p className="mt-0.5 text-sm font-semibold tabular-nums text-field-900/60">
                            Cash {formatMoney(row.cash_price_bu, row.currencyLabel)}
                          </p>
                          {row.basis_change != null && row.basis_change !== 0 ? (
                            <p className="mt-0.5 text-xs tabular-nums text-field-900/50">
                              Change {formatBasis(row.basis_change, row.currencyLabel)}
                            </p>
                          ) : null}
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ol>

              {group.visibleRows.length > 12 ? (
                <button
                  type="button"
                  onClick={() => toggleExpanded(group.currency)}
                  className="w-full border-t border-field-900/5 bg-cream px-6 py-4 text-sm font-semibold text-field-700 transition hover:bg-field-50"
                >
                  {isExpanded
                    ? `Show top 12 ${group.currency} bids`
                    : `Show all ${group.visibleRows.length} ${group.currency} bids`}
                </button>
              ) : null}
            </section>
          );
        })}
      </div>
    </div>
  );
}

export function BasisHistoryClient({
  commodity,
  cadSeries,
  usdSeries,
  cadHidden,
  usdHidden,
}: {
  commodity: string;
  cadSeries: ChartSeries[];
  usdSeries: ChartSeries[];
  cadHidden: number;
  usdHidden: number;
}) {
  const available = [
    ...(cadSeries.length ? (["CAD"] as const) : []),
    ...(usdSeries.length ? (["USD"] as const) : []),
  ];
  const [currency, setCurrency] = useState<"CAD" | "USD">(available[0] ?? "CAD");
  const series = currency === "CAD" ? cadSeries : usdSeries;
  const hidden = currency === "CAD" ? cadHidden : usdHidden;

  if (available.length === 0) {
    return (
      <p className="text-sm leading-6 text-field-900/60">
        No dated Company – Town basis history is available for {commodity} yet. History is
        built only from captured bids, so this stays empty until real quotes accumulate.
      </p>
    );
  }

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex rounded-full border border-field-900/10 bg-cream p-1" aria-label="History currency">
          {available.map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => setCurrency(option)}
              aria-pressed={currency === option}
              className={`min-h-[2.25rem] rounded-full px-4 py-1.5 text-sm font-bold transition ${
                currency === option
                  ? "bg-field-800 text-cream"
                  : "text-field-900/60 hover:text-field-900"
              }`}
            >
              {option}
            </button>
          ))}
        </div>
        <p className="text-xs text-field-900/50">
          Latest quote per Company – Town per day
          {hidden > 0 ? ` · ${hidden} more series not charted` : ""}
        </p>
      </div>
      <BasisHistoryChart
        series={series}
        ariaLabel={`${commodity} basis history in ${currency} by Company and town`}
        yLabel={`Basis $/bu ${currency}`}
        valueKind="basis"
        zeroLine
      />
      <p className="mt-3 text-xs leading-5 text-field-900/50">
        Each line is one delivery month, named after the town. Gaps are left blank rather
        than interpolated.
      </p>
    </div>
  );
}
