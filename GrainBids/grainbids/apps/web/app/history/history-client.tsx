"use client";

import { useState } from "react";
import BasisHistoryChart from "../_components/basis-history-chart";
import type { ChartSeries } from "../_components/basis-history";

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
  const [metric, setMetric] = useState<"cash" | "basis">("cash");
  const series = metric === "cash" ? cashSeries : basisSeries;
  const hidden = metric === "cash" ? cashHidden : basisHidden;

  if (cashSeries.length === 0 && basisSeries.length === 0) {
    return (
      <p className="text-sm leading-6 text-black/60">
        No dated Company – Town {commodity.toLowerCase()} bids in {currency} were captured in
        the last {days} days. Nothing is backfilled or estimated.
      </p>
    );
  }

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex rounded-full border border-black/10 bg-cream p-1" aria-label="History metric">
          {(["cash", "basis"] as const).map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => setMetric(option)}
              aria-pressed={metric === option}
              className={`min-h-[2.25rem] rounded-full px-4 py-1.5 text-sm font-bold capitalize transition ${
                metric === option
                  ? "bg-field-800 text-white"
                  : "text-black/60 hover:text-field-900"
              }`}
            >
              {option === "cash" ? "Cash price" : "Basis"}
            </button>
          ))}
        </div>
        <p className="text-xs text-black/50">
          Latest quote per Company – Town per day
          {hidden > 0 ? ` · ${hidden} more series in the table` : ""}
        </p>
      </div>

      {series.length ? (
        <BasisHistoryChart
          series={series}
          ariaLabel={`${commodity} ${metric} history in ${currency} by Company and town`}
          yLabel={`${metric === "cash" ? "Cash" : "Basis"} $/bu ${currency}`}
          valueKind={metric === "cash" ? "money" : "basis"}
          zeroLine={metric === "basis"}
        />
      ) : (
        <p className="rounded-card border border-black/10 bg-cream/70 p-4 text-sm text-black/60">
          No {metric} values were captured for these bids. The other metric may still have
          real quotes.
        </p>
      )}
      <p className="mt-3 text-xs leading-5 text-black/50">
        {currency} bids only — CAD and USD are never blended or converted. Gaps stay blank
        rather than being interpolated.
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
