import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { SHOW_FUTURES } from "@/lib/features";
import PaywallNotice from "../_components/paywall-notice";
import { filterPlausibleBids, monthYearLabel, type BidRow } from "../_components/bid-regions";
import {
  companyTownLabel,
  formatBasis,
  formatDate,
  formatMoney,
  historySeries,
  median,
  seasonalSeries,
  type HistoryApiPoint,
  type SeasonalApiPoint,
} from "../_components/basis-history";
import { HistoryChartClient, SeasonalChartClient } from "./history-client";

export const metadata = {
  title: "BidTracker — historical cash bids and basis — GrainBids",
  description:
    "Captured Company – Town cash bids over time and seasonal averages, separately in CAD and USD.",
};

const headers = buildApiHeaders();
const COMMODITIES = ["Corn", "Soybeans", "Wheat", "Oats", "Canola", "Barley"] as const;
const DAY_OPTIONS = [30, 90, 180, 365] as const;

type HistoryPayload = {
  points: HistoryApiPoint[];
  source: string | null;
  asOf: string | null;
  note: string | null;
  locationsTotal: number | null;
  locationsShown: number | null;
  truncated: boolean;
  preview: boolean;
  effectiveDays: number | null;
};

type SeasonalPayload = {
  points: SeasonalApiPoint[];
  years: number[];
  yearsCovered: number;
  yearsRequested: number;
  source: string | null;
  asOf: string | null;
  note: string | null;
};

type FetchResult<T> = { data: T | null; paywalled: boolean };

function normalizeCommodity(value: string | undefined): string {
  const wanted = (value ?? "Corn").trim().toLowerCase();
  return COMMODITIES.find((commodity) => commodity.toLowerCase() === wanted) ?? "Corn";
}

function normalizeCurrency(value: string | undefined): "CAD" | "USD" {
  return value?.trim().toUpperCase() === "USD" ? "USD" : "CAD";
}

function normalizeDays(value: string | undefined): number {
  const parsed = Number(value ?? 90);
  return DAY_OPTIONS.includes(parsed as (typeof DAY_OPTIONS)[number]) ? parsed : 90;
}

async function fetchHistory(
  commodity: string,
  currency: "CAD" | "USD",
  days: number,
): Promise<FetchResult<HistoryPayload>> {
  try {
    const params = new URLSearchParams({
      commodity,
      currency,
      days: String(days),
      max_locations: "36",
    });
    const response = await fetchResilient(`${API_BASE}/api/prices/history?${params}`, {
      next: { revalidate: 3600 },
      headers,
    });
    if (response.status === 402) return { data: null, paywalled: true };
    if (!response.ok) return { data: null, paywalled: false };
    const payload = (await response.json()) as Record<string, unknown>;
    return {
      paywalled: false,
      data: {
        points: Array.isArray(payload.points) ? (payload.points as HistoryApiPoint[]) : [],
        source: typeof payload.source === "string" ? payload.source : null,
        asOf: typeof payload.as_of === "string" ? payload.as_of : null,
        note: typeof payload.note === "string" ? payload.note : null,
        locationsTotal:
          typeof payload.locations_total === "number" ? payload.locations_total : null,
        locationsShown:
          typeof payload.locations_shown === "number" ? payload.locations_shown : null,
        truncated: payload.truncated === true,
        preview: payload.preview === true,
        effectiveDays: typeof payload.days === "number" ? payload.days : null,
      },
    };
  } catch {
    return { data: null, paywalled: false };
  }
}

async function fetchSeasonal(
  commodity: string,
  currency: "CAD" | "USD",
): Promise<FetchResult<SeasonalPayload>> {
  try {
    const params = new URLSearchParams({ commodity, currency });
    const response = await fetchResilient(`${API_BASE}/api/prices/seasonal?${params}`, {
      next: { revalidate: 3600 },
      headers,
    });
    if (response.status === 402) return { data: null, paywalled: true };
    if (!response.ok) return { data: null, paywalled: false };
    const payload = (await response.json()) as Record<string, unknown>;
    return {
      paywalled: false,
      data: {
        points: Array.isArray(payload.points) ? (payload.points as SeasonalApiPoint[]) : [],
        years: Array.isArray(payload.years) ? (payload.years as number[]) : [],
        yearsCovered: typeof payload.years_covered === "number" ? payload.years_covered : 0,
        yearsRequested:
          typeof payload.years_requested === "number" ? payload.years_requested : 5,
        source: typeof payload.source === "string" ? payload.source : null,
        asOf: typeof payload.as_of === "string" ? payload.as_of : null,
        note: typeof payload.note === "string" ? payload.note : null,
      },
    };
  } catch {
    return { data: null, paywalled: false };
  }
}

function historyHref(commodity: string, currency: string, days: number): string {
  const params = new URLSearchParams({ commodity, currency, days: String(days) });
  return `/bidtracker?${params}`;
}

function pointDate(point: HistoryApiPoint): string {
  return (point.date ?? point.quote_date ?? point.captured_at ?? "").slice(0, 10);
}

function monthName(month: number | null | undefined): string {
  const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return month != null && month >= 1 && month <= 12 ? names[month - 1] : "—";
}

export default async function HistoryPage({
  searchParams,
}: {
  searchParams?: { commodity?: string; currency?: string; days?: string };
}) {
  const commodity = normalizeCommodity(searchParams?.commodity);
  const currency = normalizeCurrency(searchParams?.currency);
  const days = normalizeDays(searchParams?.days);
  const [historyResult, seasonalResult] = await Promise.all([
    fetchHistory(commodity, currency, days),
    fetchSeasonal(commodity, currency),
  ]);

  const controls = (
    <div className="mt-6 space-y-3">
      <nav className="flex flex-wrap gap-2" aria-label="Commodity">
        {COMMODITIES.map((option) => (
          <Link
            key={option}
            href={historyHref(option, currency, days)}
            aria-current={option === commodity ? "page" : undefined}
            className={`inline-flex min-h-[2.5rem] items-center rounded-full px-4 py-2 text-sm font-bold transition ${
              option === commodity
                ? "bg-wheat text-field-900"
                : "bg-cream/10 text-cream hover:bg-cream/20"
            }`}
          >
            {option}
          </Link>
        ))}
      </nav>
      <div className="flex flex-wrap gap-2">
        <nav className="flex rounded-full bg-cream/10 p-1" aria-label="Currency">
          {(["CAD", "USD"] as const).map((option) => (
            <Link
              key={option}
              href={historyHref(commodity, option, days)}
              aria-current={option === currency ? "page" : undefined}
              className={`inline-flex min-h-[2.25rem] items-center rounded-full px-4 py-1.5 text-sm font-bold transition ${
                option === currency ? "bg-cream text-field-900" : "text-cream hover:bg-cream/10"
              }`}
            >
              {option}
            </Link>
          ))}
        </nav>
        <nav className="flex rounded-full bg-cream/10 p-1" aria-label="History range">
          {DAY_OPTIONS.map((option) => (
            <Link
              key={option}
              href={historyHref(commodity, currency, option)}
              aria-current={option === days ? "page" : undefined}
              className={`inline-flex min-h-[2.25rem] items-center rounded-full px-3.5 py-1.5 text-sm font-bold transition ${
                option === days ? "bg-cream text-field-900" : "text-cream hover:bg-cream/10"
              }`}
            >
              {option}d
            </Link>
          ))}
        </nav>
      </div>
    </div>
  );

  if (historyResult.paywalled) {
    return (
      <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 sm:py-10">
        <section className="rounded-[2rem] bg-gradient-to-br from-field-900 to-field-800 p-6 text-cream shadow-lift sm:p-10">
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">
            BidTracker
          </p>
          <h1 className="mt-2 font-serif text-4xl leading-tight tracking-tight sm:text-5xl">
            BidTracker: price history by Company – Town.
          </h1>
          <p className="mt-4 max-w-2xl text-base leading-7 text-cream/80">
            Captured cash and basis movement in CAD or USD, plus seasonal averages from real
            bids only.
          </p>
          {controls}
        </section>
        <div className="mt-6">
          <PaywallNotice siloLabel="BidsPro" feature="BidTracker price history & seasonal averages" />
        </div>
      </main>
    );
  }

  const history = historyResult.data;
  const seasonal = seasonalResult.data;
  const preview = history?.preview === true;
  const effectiveDays = history?.effectiveDays ?? days;
  const rawPoints = history?.points ?? [];
  const plausible = filterPlausibleBids(rawPoints as BidRow[], rawPoints as BidRow[]) as HistoryApiPoint[];
  const labelledPoints = plausible
    .map((point) => ({ point, label: companyTownLabel(point) }))
    .filter(
      (item): item is { point: HistoryApiPoint; label: string } =>
        Boolean(item.label) &&
        (item.point.price_kind ?? "cash_bid") === "cash_bid" &&
        item.point.currency?.toUpperCase() === currency &&
        Boolean(pointDate(item.point)),
    );
  const points = labelledPoints.map((item) => item.point);
  const companies = new Set(labelledPoints.map((item) => item.label.split(" – ")[0])).size;
  const deliveryPoints = new Set(labelledPoints.map((item) => item.label)).size;
  const dates = points.map(pointDate).filter(Boolean).sort();
  const latestDate = dates.at(-1);
  const latestPoints = latestDate ? points.filter((point) => pointDate(point) === latestDate) : [];
  const latestMedianCash = median(
    latestPoints.map((point) => point.cash_price_bu).filter((value): value is number => value != null),
  );
  const latestMedianBasis = median(
    latestPoints.map((point) => point.basis).filter((value): value is number => value != null),
  );
  const cashHistory = historySeries(points, "cash", currency, 36);
  const basisHistory = historySeries(points, "basis", currency, 36);
  const seasonalChart = seasonalSeries(seasonal?.points ?? [], currency);
  const seasonalObservations = (seasonal?.points ?? []).reduce(
    (total, point) => total + (point.observations ?? 0),
    0,
  );
  const recentRows = [...labelledPoints]
    .sort(
      (a, b) =>
        pointDate(b.point).localeCompare(pointDate(a.point)) ||
        (b.point.cash_price_bu ?? 0) - (a.point.cash_price_bu ?? 0) ||
        a.label.localeCompare(b.label),
    )
    .slice(0, 50);
  const heldOff = Math.max(0, rawPoints.length - labelledPoints.length);

  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 sm:py-10">
      <section className="overflow-hidden rounded-[2rem] bg-gradient-to-br from-field-900 to-field-800 text-cream shadow-lift">
        <div className="grid gap-8 p-6 sm:p-10 lg:grid-cols-[minmax(0,1.35fr)_minmax(300px,0.65fr)]">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">
              BidTracker
            </p>
            <h1 className="mt-2 font-serif text-4xl leading-tight tracking-tight sm:text-5xl">
              BidTracker: how cash bids moved.
            </h1>
            <p className="mt-4 max-w-2xl text-base leading-7 text-cream/80">
              Captured {commodity.toLowerCase()} bids in {currency}. Pick up to six
              Company – Town series and see cash price and basis together; CAD and USD are
              never blended or converted.
            </p>
            {controls}
          </div>

          <div className="grid content-start gap-3 sm:grid-cols-3 lg:grid-cols-1">
            <div className="rounded-card border border-cream/15 bg-cream/[0.07] p-4">
              <p className="text-3xl font-bold tabular-nums">{points.length}</p>
              <p className="mt-1 text-sm text-cream/70">
                captured {currency} bids in {effectiveDays} days
              </p>
            </div>
            <div className="rounded-card border border-cream/15 bg-cream/[0.07] p-4">
              <p className="text-3xl font-bold tabular-nums">{companies}</p>
              <p className="mt-1 text-sm text-cream/70">
                companies · {deliveryPoints} delivery points
              </p>
            </div>
            <div className="rounded-card border border-cream/15 bg-cream/[0.07] p-4">
              <p className="text-lg font-bold">
                {dates.length ? `${formatDate(dates[0])} – ${formatDate(latestDate)}` : "—"}
              </p>
              <p className="mt-1 text-sm text-cream/70">actual captured date range</p>
            </div>
          </div>
        </div>

        {latestDate ? (
          <div className="grid border-t border-cream/10 md:grid-cols-3">
            <div className="border-cream/10 p-6 md:border-r sm:px-10">
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-wheat">Latest capture</p>
              <p className="mt-2 text-2xl font-bold">{formatDate(latestDate)}</p>
              <p className="mt-1 text-sm text-cream/65">{latestPoints.length} bids that day</p>
            </div>
            <div className="border-cream/10 p-6 md:border-r sm:px-10">
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-wheat">Median cash</p>
              <p className="mt-2 text-2xl font-bold tabular-nums">
                {formatMoney(latestMedianCash, currency)}
              </p>
              <p className="mt-1 text-sm text-cream/65">across labelled bids that day</p>
            </div>
            <div className="p-6 sm:px-10">
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-wheat">Median basis</p>
              <p className="mt-2 text-2xl font-bold tabular-nums">
                {formatBasis(latestMedianBasis, currency)}
              </p>
              <p className="mt-1 text-sm text-cream/65">futures month only; no futures price shown</p>
            </div>
          </div>
        ) : null}
      </section>

      {preview ? (
        <section className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-card border border-wheat/60 bg-wheat/15 p-5 shadow-card">
          <p className="max-w-3xl text-sm leading-6 text-field-900">
            <strong>Free preview:</strong> real captured bids from the last {effectiveDays} days
            at up to 6 delivery points. <strong>BidsPro</strong> unlocks 90–365 days, up to 36
            delivery points, and seasonal averages.
          </p>
          <Link href="/pricing" className="gb-btn-primary shrink-0">
            See BidsPro
          </Link>
        </section>
      ) : null}

      {!history ? (
        <section className="mt-6 rounded-card border border-brass/50 bg-wheat/15 p-6 shadow-card">
          <h2 className="font-serif text-2xl tracking-tight text-field-900">
            Price history unavailable right now
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-field-900">
            The live bid service did not answer, so no historical prices are shown rather than
            presenting stale or invented values.
          </p>
          <Link href="/best-bids" className="gb-btn-primary mt-4">
            Search best bids
          </Link>
        </section>
      ) : (
        <section className="mt-6 rounded-card border border-field-900/10 bg-cream p-5 shadow-card sm:p-7">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <p className="gb-eyebrow">
                {commodity} · {currency} · {effectiveDays} days{preview ? " · free preview" : ""}
              </p>
              <h2 className="mt-1 font-serif text-3xl tracking-tight text-field-900">
                Cash and basis over time
              </h2>
            </div>
            <Link
              href={`/basis?commodity=${encodeURIComponent(commodity)}`}
              className="text-sm font-bold text-field-700 hover:underline"
            >
              Open current basis board →
            </Link>
          </div>
          <div className="mt-4">
            <HistoryChartClient
              commodity={commodity}
              currency={currency}
              days={days}
              cashSeries={cashHistory.series}
              basisSeries={basisHistory.series}
              cashHidden={cashHistory.hiddenCount}
              basisHidden={basisHistory.hiddenCount}
            />
          </div>
          {history?.truncated ? (
            <p className="mt-3 text-xs leading-5 text-field-900/50">
              Showing the {history.locationsShown ?? "best-covered"} locations with the most
              captured days
              {history.locationsTotal
                ? ` of ${history.locationsTotal} locations with ${commodity.toLowerCase()} bids in this window`
                : ""}
              . Narrow the range or currency to see others.
            </p>
          ) : null}
          {heldOff > 0 ? (
            <p className="mt-3 text-xs leading-5 text-field-900/50">
              {heldOff} captured row{heldOff === 1 ? " was" : "s were"} held off this chart
              because a proven Company – Town, selected currency, standing-bid type, or
              plausible cash price could not be established.
            </p>
          ) : null}
        </section>
      )}

      <section className="mt-6 rounded-card border border-field-900/10 bg-cream p-5 shadow-card sm:p-7">
        <p className="gb-eyebrow">Seasonal pattern · {currency}</p>
        <h2 className="mt-1 font-serif text-3xl tracking-tight text-field-900">
          {commodity} by week of year
        </h2>
        {seasonalResult.paywalled ? (
          <div className="mt-3">
            <PaywallNotice siloLabel="BidsPro" feature="BidTracker seasonal averages" />
          </div>
        ) : !seasonal ? (
          <p className="mt-3 rounded-card border border-brass/50 bg-wheat/15 p-4 text-sm leading-6 text-field-900">
            Seasonal averages did not answer. They are left blank rather than estimated.
          </p>
        ) : seasonalChart.length === 0 ? (
          <p className="mt-3 max-w-3xl text-sm leading-6 text-field-900/60">
            No seasonal average can be computed yet for {commodity} in {currency}. A week needs
            real captured bids in that currency; missing weeks and years are not invented.
          </p>
        ) : (
          <>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-field-900/60">
              Average cash price by ISO week across {seasonal.yearsCovered} year
              {seasonal.yearsCovered === 1 ? "" : "s"} actually present
              {seasonal.years.length ? ` (${seasonal.years.join(", ")})` : ""}, from{" "}
              {seasonalObservations} observations. Each year is averaged first, so a year with
              many quotes does not outweigh a year with few.
            </p>
            <div className="mt-4">
              <SeasonalChartClient commodity={commodity} currency={currency} series={seasonalChart} />
            </div>
            <details className="gb-faq mt-5">
              <summary>
                <span>Seasonal values by week</span>
                <span aria-hidden className="text-field-700">＋</span>
              </summary>
              <div className="max-h-[28rem] overflow-auto border-t border-field-900/5 px-5 py-4">
                <table className="min-w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                      <th className="px-2 py-2">ISO week</th>
                      <th className="px-2 py-2">Month</th>
                      <th className="px-2 py-2 text-right">Seasonal average</th>
                      <th className="px-2 py-2 text-right">Years</th>
                      <th className="px-2 py-2 text-right">Observations</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(seasonal.points ?? []).map((point, index) => (
                      <tr key={`${point.week}-${index}`} className="border-b border-field-900/5">
                        <td className="px-2 py-2">{point.week ?? "—"}</td>
                        <td className="px-2 py-2">{monthName(point.month)}</td>
                        <td className="px-2 py-2 text-right font-semibold tabular-nums">
                          {formatMoney(point.average_cash_price_bu, currency)}
                        </td>
                        <td className="px-2 py-2 text-right">
                          {point.years?.length ? point.years.join(", ") : "—"}
                        </td>
                        <td className="px-2 py-2 text-right">{point.observations ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </>
        )}
      </section>

      {recentRows.length ? (
        <section className="mt-6 overflow-hidden rounded-card border border-field-900/10 bg-cream shadow-card">
          <div className="px-5 py-5 sm:px-7">
            <p className="gb-eyebrow">Recent captured bids</p>
            <h2 className="mt-1 font-serif text-3xl tracking-tight text-field-900">
              Latest {recentRows.length} rows
            </h2>
            <p className="mt-2 text-sm leading-6 text-field-900/60">
              Cash and basis are labelled {currency}. Delivery and futures are shown by month
              only.
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-field-50 text-xs uppercase tracking-wide text-field-900/50">
                <tr>
                  <th className="px-5 py-3">Date</th>
                  <th className="px-3 py-3">Company – Town</th>
                  <th className="px-3 py-3">Delivery | Futures</th>
                  <th className="px-3 py-3 text-right">Cash</th>
                  <th className="px-5 py-3 text-right">Basis</th>
                </tr>
              </thead>
              <tbody>
                {recentRows.map(({ point, label }, index) => {
                  const delivery =
                    monthYearLabel(point.delivery_label ?? point.delivery_month) ??
                    "Delivery month on board";
                  const futures = monthYearLabel(point.futures_month);
                  return (
                    <tr
                      key={`${pointDate(point)}-${label}-${delivery}-${index}`}
                      className="border-t border-field-900/5"
                    >
                      <td className="whitespace-nowrap px-5 py-3">{formatDate(pointDate(point))}</td>
                      <td className="px-3 py-3 font-semibold text-field-900">
                        {label}
                        {point.state_province ? (
                          <span className="block text-xs font-normal text-field-900/50">
                            {point.state_province}
                            {point.country ? `, ${point.country}` : ""}
                          </span>
                        ) : null}
                      </td>
                      <td className="px-3 py-3 text-field-900/65">
                        {delivery === "Delivery month on board" ? delivery : `${delivery} delivery`}
                        {futures ? ` | Futures: ${futures}` : ""}
                      </td>
                      <td className="px-3 py-3 text-right font-bold tabular-nums text-field-900">
                        {formatMoney(point.cash_price_bu, currency)}
                      </td>
                      <td className="px-5 py-3 text-right font-semibold tabular-nums text-field-900/70">
                        {formatBasis(point.basis, currency)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      <section className="mt-6 grid gap-4 md:grid-cols-3">
        {[
          {
            title: "Current basis board",
            body: "Rank today's strongest Company – Town basis separately in CAD and USD.",
            href: `/basis?commodity=${encodeURIComponent(commodity)}`,
            cta: "Open basis",
          },
          {
            title: "Search bids near you",
            body: "Find current cash bids by haul radius, delivery month, cash price, or basis.",
            href: "/best-bids",
            cta: "Open best bids",
          },
          ...(SHOW_FUTURES ? [{
            title: "Futures settlements",
            body: "Prior-day settlement context, labelled by trade date and kept off the cash chart.",
            href: "/futures",
            cta: "Open futures",
          }] : []),
        ].map((card) => (
          <Link key={card.href} href={card.href} className="gb-card-link block p-5">
            <h2 className="font-serif text-xl tracking-tight text-field-900">{card.title}</h2>
            <p className="mt-2 text-sm leading-6 text-field-900/60">{card.body}</p>
            <span className="mt-4 inline-block text-sm font-bold text-field-700">{card.cta} →</span>
          </Link>
        ))}
      </section>

      {history?.source || seasonal?.source ? (
        <p className="mt-5 text-xs leading-5 text-field-900/45">
          Source: {history?.source ?? seasonal?.source}
          {history?.asOf || seasonal?.asOf
            ? ` As of ${formatDate(history?.asOf ?? seasonal?.asOf)}.`
            : ""}
        </p>
      ) : null}
    </main>
  );
}
