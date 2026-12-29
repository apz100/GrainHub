"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import {
  barWidth,
  buildComparison,
  commodityFacets,
  currencyFacets,
  filterRows,
  formatBasis,
  formatPrice,
  groupRows,
  kindLabel,
  latestQuoteDate,
  regionFacets,
  type KindFilter,
  type RegionalRow,
  type RegionSort,
} from "./regional-prices-data";
import ConfirmDropdownInput from "../_components/confirm-dropdown-input";

const REGION_PAGE = 24;
const ROWS_PER_CARD = 8;
const COMPARE_ROWS = 12;

function Chip({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`rounded-full border px-3 py-1.5 text-sm font-medium transition ${
        active
          ? "border-field-900 bg-field-900 text-cream"
          : "border-field-900/15 bg-cream text-ink hover:border-field-600 hover:text-field-800"
      }`}
    >
      {children}
    </button>
  );
}

export default function RegionalPricesClient({
  rows,
  initialCommodity,
  initialRegion,
}: {
  rows: RegionalRow[];
  initialCommodity?: string;
  initialRegion?: string;
}) {
  const commodities = useMemo(() => commodityFacets(rows), [rows]);
  const currencies = useMemo(() => currencyFacets(rows), [rows]);
  const regions = useMemo(() => regionFacets(rows), [rows]);
  const latest = useMemo(() => latestQuoteDate(rows), [rows]);
  const tradeCount = useMemo(
    () => rows.filter((r) => r.price_kind === "trade").length,
    [rows]
  );

  const [query, setQuery] = useState(initialRegion ?? "");
  const [selected, setSelected] = useState<string[]>(() => {
    if (!initialCommodity) return [];
    const match = commodities.find(
      (c) => c.value.toLowerCase() === initialCommodity.toLowerCase()
    );
    return match ? [match.value] : [];
  });
  const [kind, setKind] = useState<KindFilter>("all");
  const [currency, setCurrency] = useState("all");
  const [sort, setSort] = useState<RegionSort>("alpha");
  const [shownRegions, setShownRegions] = useState(REGION_PAGE);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [compareCommodity, setCompareCommodity] = useState<string>(
    () =>
      commodities.find((c) => c.value.toLowerCase() === "corn")?.value ??
      commodities[0]?.value ??
      ""
  );
  const [compareDelivery, setCompareDelivery] = useState<string | null>(null);

  const filtered = useMemo(
    () => filterRows(rows, { query, commodities: selected, kind, currency }),
    [rows, query, selected, kind, currency]
  );
  const groups = useMemo(() => groupRows(filtered, sort), [filtered, sort]);
  const comparison = useMemo(
    () =>
      compareCommodity
        ? buildComparison(rows, compareCommodity, kind, compareDelivery)
        : null,
    [rows, compareCommodity, kind, compareDelivery]
  );

  const toggleCommodity = (value: string) => {
    setSelected((prev) =>
      prev.includes(value) ? prev.filter((c) => c !== value) : [...prev, value]
    );
    setShownRegions(REGION_PAGE);
  };
  const clearFilters = () => {
    setQuery("");
    setSelected([]);
    setKind("all");
    setCurrency("all");
    setShownRegions(REGION_PAGE);
  };
  const hasFilters =
    query.trim() !== "" || selected.length > 0 || kind !== "all" || currency !== "all";

  return (
    <>
      {/* Hero */}
      <section className="rounded-card bg-field-900 px-5 py-8 text-cream shadow-card sm:px-8 sm:py-10">
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-wheat">
          Regional prices · Free
        </p>
        <h1 className="mt-2 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
          What grain is worth, region by region.
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-cream/80">
          Published regional averages (USDA AMS state reports, PDQ, GrainWiz) and
          completed trades — free for everyone, no account. These are prices for a
          region, or prices something actually sold for. They are{" "}
          <strong className="text-cream">not standing cash bids at an elevator</strong>,
          which is why they live here instead of on Best Bids. Every price keeps its
          own currency and source date; nothing is converted or blended.
        </p>
        <div className="mt-6 flex flex-wrap gap-x-8 gap-y-3 text-sm">
          <span>
            <strong className="text-xl">{regions.length}</strong>{" "}
            <span className="text-cream/70">regions</span>
          </span>
          <span>
            <strong className="text-xl">{rows.length}</strong>{" "}
            <span className="text-cream/70">prices</span>
          </span>
          <span>
            <strong className="text-xl">{commodities.length}</strong>{" "}
            <span className="text-cream/70">grains</span>
          </span>
          {tradeCount > 0 && (
            <span>
              <strong className="text-xl">{tradeCount}</strong>{" "}
              <span className="text-cream/70">completed trades</span>
            </span>
          )}
          {latest && (
            <span>
              <strong className="text-xl">{latest}</strong>{" "}
              <span className="text-cream/70">latest quote</span>
            </span>
          )}
        </div>
        <Link
          href="/best-bids"
          className="mt-6 inline-flex rounded-full bg-wheat px-4 py-2 text-sm font-semibold text-field-900 hover:brightness-105"
        >
          Looking for a bid you can sell at? Search best bids →
        </Link>
      </section>

      {/* Compare regions */}
      {comparison && commodities.length > 0 && (
        <section className="mt-6 rounded-card border border-field-900/10 bg-cream p-5 shadow-card sm:p-6">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="font-serif text-2xl tracking-tight">
              Compare regions — {comparison.commodity}
            </h2>
            <p className="text-xs text-field-900/55">
              Same delivery, ranked only inside each currency. Averages and trades,
              not bids.
            </p>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {commodities.slice(0, 10).map((facet) => (
              <Chip
                key={facet.value}
                active={compareCommodity === facet.value}
                onClick={() => {
                  setCompareCommodity(facet.value);
                  setCompareDelivery(null);
                }}
              >
                {facet.value}
              </Chip>
            ))}
          </div>
          {comparison.deliveries.length > 1 && (
            <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
              <span className="text-field-900/55">Delivery:</span>
              {comparison.deliveries.slice(0, 8).map((facet) => (
                <Chip
                  key={facet.value}
                  active={comparison.delivery === facet.value}
                  onClick={() => setCompareDelivery(facet.value)}
                >
                  {facet.value} ({facet.count})
                </Chip>
              ))}
            </div>
          )}
          {comparison.buckets.length === 0 ? (
            <p className="mt-4 text-sm text-field-900/60">
              No {comparison.commodity} regional prices stored for this selection yet.
            </p>
          ) : (
            <div className="mt-5 grid gap-6 lg:grid-cols-2">
              {comparison.buckets.map((bucket) => (
                <div key={`${bucket.currency ?? "unknown"}-${bucket.unit}`}>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-field-900/50">
                    {bucket.currency ?? "Currency unknown"} · $
                    {bucket.unit === "mt" ? "/t" : "/bu"} · {comparison.delivery}
                  </h3>
                  <ul className="mt-3 space-y-2">
                    {bucket.entries.slice(0, COMPARE_ROWS).map((entry, idx) => (
                      <li key={`${entry.region}-${idx}`} className="text-sm">
                        <div className="flex items-baseline justify-between gap-3">
                          <span className="min-w-0 truncate font-medium">{entry.region}</span>
                          <span className="shrink-0 font-semibold">
                            ${entry.price.toFixed(2)}
                            {bucket.unit === "mt" ? "/t" : "/bu"}
                            {bucket.currency ? ` ${bucket.currency}` : ""}
                          </span>
                        </div>
                        <div className="mt-1 h-2 overflow-hidden rounded-full bg-field-50">
                          <div
                            className={`h-full rounded-full ${idx === 0 ? "bg-wheat" : "bg-field-600"}`}
                            style={{ width: `${barWidth(entry.price, bucket.min, bucket.max)}%` }}
                          />
                        </div>
                        <div className="mt-0.5 text-xs text-field-900/50">
                          {[formatBasis(entry.basis), entry.quoteDate, entry.source]
                            .filter(Boolean)
                            .join(" · ")}
                        </div>
                      </li>
                    ))}
                  </ul>
                  {bucket.entries.length > COMPARE_ROWS && (
                    <p className="mt-2 text-xs text-field-900/50">
                      Top {COMPARE_ROWS} of {bucket.entries.length} regions shown.
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Filters */}
      <section className="mt-6 rounded-card border border-field-900/10 bg-cream p-5 shadow-card sm:p-6">
        <div className="flex flex-wrap items-center gap-3">
          <label className="min-w-[220px] flex-1">
            <span className="sr-only">Search region, grain or source</span>
            <ConfirmDropdownInput
              value={query}
              onChange={(v) => {
                setQuery(v);
                setShownRegions(REGION_PAGE);
              }}
              placeholder="Search region, grain or source…"
              ariaLabel="Search region, grain or source"
              places={false}
              extraSuggestions={[
                ...regions.map((r) => ({ label: r.value, detail: "Region — tap to filter", icon: "📍" })),
                ...commodities.map((c) => ({ label: c.value, detail: "Grain — tap to filter", icon: "🌽" })),
              ]}
              className="w-full rounded-full border border-field-900/15 bg-cream px-4 py-2.5 text-sm outline-none focus:border-field-600"
            />
          </label>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Price kind">
            <Chip active={kind === "all"} onClick={() => setKind("all")}>
              All prices
            </Chip>
            <Chip
              active={kind === "regional_average"}
              onClick={() => setKind("regional_average")}
            >
              Regional averages
            </Chip>
            <Chip active={kind === "trade"} onClick={() => setKind("trade")}>
              Completed trades
            </Chip>
          </div>
          {currencies.length > 1 && (
            <div className="flex flex-wrap gap-2" role="group" aria-label="Currency">
              <Chip active={currency === "all"} onClick={() => setCurrency("all")}>
                All currencies
              </Chip>
              {currencies.map((facet) => (
                <Chip
                  key={facet.value}
                  active={currency === facet.value}
                  onClick={() => setCurrency(facet.value)}
                >
                  {facet.value} ({facet.count})
                </Chip>
              ))}
            </div>
          )}
          <label className="flex items-center gap-2 text-sm text-field-900/60">
            Sort regions
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value as RegionSort)}
              className="rounded-full border border-field-900/15 bg-cream px-3 py-2 text-sm text-ink"
            >
              <option value="alpha">A–Z</option>
              <option value="rows">Most prices</option>
              <option value="latest">Latest quote</option>
            </select>
          </label>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          {commodities.map((facet) => (
            <Chip
              key={facet.value}
              active={selected.includes(facet.value)}
              onClick={() => toggleCommodity(facet.value)}
            >
              {facet.value} ({facet.count})
            </Chip>
          ))}
        </div>
        <p className="mt-4 text-sm text-field-900/60" aria-live="polite">
          {filtered.length} of {rows.length} prices · {groups.length} regions
          {hasFilters && (
            <>
              {" · "}
              <button
                type="button"
                onClick={clearFilters}
                className="font-medium text-field-800 underline underline-offset-2"
              >
                Clear filters
              </button>
            </>
          )}
        </p>
      </section>

      {/* Region cards */}
      {groups.length === 0 ? (
        <section className="mt-6 rounded-card border border-field-900/10 bg-cream p-6 shadow-card">
          <h2 className="text-lg font-semibold">No regional prices match</h2>
          <p className="mt-2 text-sm text-field-900/60">
            Nothing stored fits those filters. Clear them to see every region, or
            search standing cash bids instead.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={clearFilters}
              className="rounded-full border border-field-900/20 bg-cream px-4 py-2 text-sm font-medium hover:border-field-900/40"
            >
              Clear filters
            </button>
            <Link
              href="/best-bids"
              className="rounded-full bg-field-900 px-4 py-2 text-sm font-semibold text-cream"
            >
              Search best bids
            </Link>
          </div>
        </section>
      ) : (
        <>
          <div className="mt-6 grid gap-4 lg:grid-cols-2">
            {groups.slice(0, shownRegions).map((group) => {
              const isExpanded = expanded.has(group.key);
              const visible = isExpanded
                ? group.rows
                : group.rows.slice(0, ROWS_PER_CARD);
              return (
                <section
                  key={group.key}
                  className="rounded-card border border-field-900/10 bg-cream p-5 shadow-card"
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h2 className="text-lg font-semibold">{group.region}</h2>
                    <span className="rounded-full border border-field-900/15 px-2 py-0.5 text-xs font-medium text-field-900/60">
                      {group.currency ?? "currency unknown"}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-field-900/50">
                    {group.rows.length} price{group.rows.length === 1 ? "" : "s"}
                    {group.latestDate ? ` · latest ${group.latestDate}` : ""}
                  </p>
                  <ul className="mt-3 divide-y divide-field-900/5">
                    {visible.map((row, idx) => (
                      <li
                        key={`${row.commodity_name}-${row.delivery_label}-${row.price_kind}-${idx}`}
                        className="flex items-baseline justify-between gap-3 py-2 text-sm"
                      >
                        <div className="min-w-0">
                          <span className="font-medium">{row.commodity_name}</span>{" "}
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                              row.price_kind === "trade"
                                ? "bg-wheat/40 text-field-900"
                                : "bg-field-50 text-field-800"
                            }`}
                          >
                            {kindLabel(row.price_kind)}
                          </span>
                          <div className="mt-0.5 truncate text-xs text-field-900/50">
                            {[
                              row.delivery_label,
                              row.quote_date ?? row.captured_at?.slice(0, 10),
                              row.source,
                            ]
                              .filter(Boolean)
                              .join(" · ")}
                          </div>
                        </div>
                        <div className="shrink-0 text-right">
                          <div className="font-semibold">{formatPrice(row)}</div>
                          {formatBasis(row.basis) && (
                            <div
                              className={`text-xs ${
                                (row.basis ?? 0) >= 0 ? "text-field-700" : "text-red-700"
                              }`}
                            >
                              {formatBasis(row.basis)}
                            </div>
                          )}
                        </div>
                      </li>
                    ))}
                  </ul>
                  {group.rows.length > ROWS_PER_CARD && (
                    <button
                      type="button"
                      onClick={() =>
                        setExpanded((prev) => {
                          const next = new Set(prev);
                          if (next.has(group.key)) next.delete(group.key);
                          else next.add(group.key);
                          return next;
                        })
                      }
                      className="mt-3 text-sm font-medium text-field-800 underline underline-offset-2"
                    >
                      {isExpanded
                        ? "Show fewer"
                        : `Show all ${group.rows.length} prices`}
                    </button>
                  )}
                </section>
              );
            })}
          </div>
          {groups.length > shownRegions && (
            <div className="mt-6 text-center">
              <button
                type="button"
                onClick={() => setShownRegions((n) => n + REGION_PAGE)}
                className="rounded-full border border-field-900/20 bg-cream px-5 py-2.5 text-sm font-medium hover:border-field-600"
              >
                Show more regions ({groups.length - shownRegions} remaining)
              </button>
            </div>
          )}
        </>
      )}

      <p className="mt-8 text-xs leading-relaxed text-field-900/50">
        One row per region, grain, delivery and kind — the latest stored quote.
        Regional averages come from USDA AMS state reports, PDQ and GrainWiz;
        trades are completed sales. Prices are shown in their stored currency and
        unit and are never converted or ranked across currencies. Confirm any
        price with the buyer before selling — for standing cash bids by radius,
        use{" "}
        <Link href="/best-bids" className="font-medium text-field-800 underline underline-offset-2">
          Best Bids
        </Link>
        .
      </p>
    </>
  );
}
