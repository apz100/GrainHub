"use client";

import { useMemo, useState } from "react";
import BasisHistoryChart from "../_components/basis-history-chart";
import ConfirmDropdownInput from "../_components/confirm-dropdown-input";
import type { ChartSeries } from "../_components/basis-history";

const MAX_SELECTED = 6;

export function HistoryChartClient({
  commodity,
  currency,
  days,
  cashSeries,
  basisSeries,
  cashHidden,
  basisHidden,
}: {
  commodity: string;
  currency: "CAD" | "USD";
  days: number;
  cashSeries: ChartSeries[];
  basisSeries: ChartSeries[];
  cashHidden: number;
  basisHidden: number;
}) {
  // One picker drives both charts: cash on top, basis below, same
  // Company – Town · delivery series selected on each.
  const pool = useMemo(() => {
    const names = new Map<string, number>();
    for (const series of [...cashSeries, ...basisSeries]) {
      names.set(series.name, Math.max(names.get(series.name) ?? 0, series.points.length));
    }
    return [...names.entries()]
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .map(([name, points]) => ({ name, points }));
  }, [cashSeries, basisSeries]);

  const [selected, setSelected] = useState<string[]>(() =>
    pool.slice(0, MAX_SELECTED).map((item) => item.name),
  );
  const [query, setQuery] = useState("");

  if (cashSeries.length === 0 && basisSeries.length === 0) {
    return (
      <p className="text-sm leading-6 text-field-900/60">
        No dated Company – Town {commodity.toLowerCase()} bids in {currency} were captured in
        the last {days} days. Nothing is backfilled or estimated.
      </p>
    );
  }

  const selectedSet = new Set(selected);
  const shownCash = cashSeries.filter((series) => selectedSet.has(series.name));
  const shownBasis = basisSeries.filter((series) => selectedSet.has(series.name));
  const hidden = Math.max(cashHidden, basisHidden);
  const visiblePool = pool.filter((item) =>
    item.name.toLowerCase().includes(query.trim().toLowerCase()),
  );

  function toggle(name: string) {
    setSelected((previous) => {
      if (previous.includes(name)) return previous.filter((item) => item !== name);
      if (previous.length >= MAX_SELECTED) return previous;
      return [...previous, name];
    });
  }

  return (
    <div>
      <div className="rounded-card border border-field-900/10 bg-cream/60 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="block min-w-[220px] flex-1">
            <span className="text-sm font-semibold text-field-900">
              Company – Town series
            </span>
            <span className="mt-1.5 block">
              <ConfirmDropdownInput
                value={query}
                onChange={setQuery}
                placeholder="Search company or town…"
                ariaLabel="Search company or town"
                remote={false}
                className="min-h-[2.75rem] w-full rounded-xl border border-field-900/15 bg-cream px-3 py-2 text-sm outline-none transition focus:border-field-700 focus:ring-2 focus:ring-field-100"
                extraSuggestions={pool.map((item) => ({
                  label: item.name,
                  detail: "Company – Town series — tap to filter",
                }))}
              />
            </span>
          </label>
          <p className="text-xs text-field-900/50" role="status">
            {selected.length} of {MAX_SELECTED} selected · latest quote per day
            {hidden > 0 ? ` · ${hidden} more series in the table below` : ""}
          </p>
        </div>
        <ul
          className="mt-3 flex max-h-40 flex-wrap gap-2 overflow-y-auto"
          aria-label="Pick Company and town series to chart"
        >
          {visiblePool.map((item) => {
            const on = selectedSet.has(item.name);
            const full = !on && selected.length >= MAX_SELECTED;
            return (
              <li key={item.name}>
                <button
                  type="button"
                  onClick={() => toggle(item.name)}
                  aria-pressed={on}
                  disabled={full}
                  className={`inline-flex min-h-[2.25rem] items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                    on
                      ? "border-field-800 bg-field-800 text-cream"
                      : full
                        ? "border-field-900/10 bg-cream text-field-900/30"
                        : "border-field-900/15 bg-cream text-field-900 hover:border-field-700"
                  }`}
                >
                  {item.name}
                  <span className={on ? "font-normal text-cream/70" : "font-normal text-field-900/45"}>
                    {item.points} days
                  </span>
                </button>
              </li>
            );
          })}
          {visiblePool.length === 0 ? (
            <li className="text-sm text-field-900/55">No series match that search.</li>
          ) : null}
        </ul>
      </div>

      {selected.length === 0 ? (
        <p className="mt-4 rounded-card border border-field-900/10 bg-cream/70 p-4 text-sm text-field-900/60">
          Pick at least one Company – Town series above to chart it.
        </p>
      ) : (
        <>
          <h3 className="mt-6 font-serif text-2xl tracking-tight text-field-900">
            Cash price
          </h3>
          {shownCash.length ? (
            <BasisHistoryChart
              series={shownCash}
              ariaLabel={`${commodity} cash price history in ${currency} by Company and town`}
              yLabel={`Cash $/bu ${currency}`}
              valueKind="money"
            />
          ) : (
            <p className="mt-2 rounded-card border border-field-900/10 bg-cream/70 p-4 text-sm text-field-900/60">
              No cash values were captured for the selected series.
            </p>
          )}

          <h3 className="mt-8 font-serif text-2xl tracking-tight text-field-900">Basis</h3>
          {shownBasis.length ? (
            <BasisHistoryChart
              series={shownBasis}
              ariaLabel={`${commodity} basis history in ${currency} by Company and town`}
              yLabel={`Basis $/bu ${currency}`}
              valueKind="basis"
              zeroLine
            />
          ) : (
            <p className="mt-2 rounded-card border border-field-900/10 bg-cream/70 p-4 text-sm text-field-900/60">
              No basis values were captured for the selected series.
            </p>
          )}
        </>
      )}
      <p className="mt-3 text-xs leading-5 text-field-900/50">
        {currency} bids only — CAD and USD are never blended or converted. Each line is one
        delivery month; gaps stay blank rather than being interpolated.
      </p>
    </div>
  );
}

export function SeasonalChartClient({
  commodity,
  currency,
  series,
}: {
  commodity: string;
  currency: "CAD" | "USD";
  series: ChartSeries[];
}) {
  if (series.length === 0) return null;
  return (
    <BasisHistoryChart
      series={series}
      ariaLabel={`${commodity} seasonal average cash price by week in ${currency}`}
      yLabel={`Seasonal avg $/bu ${currency}`}
      valueKind="money"
      xKind="week"
    />
  );
}
