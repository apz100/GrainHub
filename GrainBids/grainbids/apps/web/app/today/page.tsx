import Link from "next/link";
import {
  buyerLocationLabel,
  displayCurrency,
  filterHomepageBids,
  filterPlausibleBids,
} from "../_components/bid-regions";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { SHOW_FUTURES } from "@/lib/features";
import {
  flattenBestBidGroups,
  formatBasis,
  formatCashBu,
  formatSettlement,
  isExcludedTodayBasisRow,
  settlementFeedFromPayload,
  topBidPerCommodityCurrency,
  type SettlementFeed,
  type TodayBasisRow,
  type TodayBidRow,
} from "./today-data";

const headers = buildApiHeaders();

export const metadata = {
  title: "Today | GrainBids",
  description:
    SHOW_FUTURES
      ? "Today's top cash bids, corn basis, next report release, prior-day settlements, and source health."
      : "Today's top cash bids, corn basis, next report release, and source health.",
};

type CalendarEvent = {
  id?: string | null;
  report?: string | null;
  report_type?: string | null;
  title?: string | null;
  publisher?: string | null;
  release_at?: string | null;
  release_time_et?: string | null;
  scheduled_at?: string | null;
  next_release?: string | null;
  release_date?: string | null;
  frequency?: string | null;
  cadence?: string | null;
  description?: string | null;
  days_until?: number | null;
  is_today?: boolean | null;
  source_url?: string | null;
};

type SourceHealthCounts = {
  live?: number | null;
  stale?: number | null;
  broken?: number | null;
  unknown?: number | null;
  total?: number | null;
};

function arrayFrom(payload: unknown, keys: string[]): unknown[] {
  if (Array.isArray(payload)) return payload;
  if (payload && typeof payload === "object") {
    const obj = payload as Record<string, unknown>;
    for (const key of keys) {
      if (Array.isArray(obj[key])) return obj[key] as unknown[];
    }
  }
  return [];
}

async function fetchBestBids(): Promise<TodayBidRow[]> {
  try {
    const res = await fetchResilient(`${API_BASE}/api/best-bids?limit=30`, {
      cache: "no-store",
      headers,
      timeoutMs: 60_000,
      retries: 0,
    });
    if (!res.ok) return [];
    const rows = flattenBestBidGroups(await res.json());
    // Public showcase rules: real company bids only, Company – Town
    // on every row, outlier guard applied, no North Gower feature
    // and no regional averages dressed up as bids.
    const eligible = filterHomepageBids(rows).filter((row) =>
      buyerLocationLabel(row).includes(" · ")
    ) as TodayBidRow[];
    return topBidPerCommodityCurrency(filterPlausibleBids(eligible) as TodayBidRow[]);
  } catch {
    return [];
  }
}

async function fetchBasis(): Promise<TodayBasisRow[]> {
  try {
    const res = await fetchResilient(`${API_BASE}/api/basis/tracker?commodity=corn`, {
      cache: "no-store",
      headers,
      timeoutMs: 60_000,
      retries: 0,
    });
    if (!res.ok) return [];
    const payload = await res.json();
    return (arrayFrom(payload, ["ranked", "rows", "tracker", "items"]) as TodayBasisRow[]).filter(
      (row) => !isExcludedTodayBasisRow(row)
    );
  } catch {
    return [];
  }
}

async function fetchCalendar(): Promise<CalendarEvent[]> {
  try {
    const res = await fetchResilient(`${API_BASE}/api/research/calendar`, {
      cache: "no-store",
      headers,
      timeoutMs: 60_000,
      retries: 0,
    });
    if (!res.ok) return [];
    return arrayFrom(await res.json(), [
      "events",
      "upcoming",
      "calendar",
      "rows",
      "items",
    ]) as CalendarEvent[];
  } catch {
    return [];
  }
}

async function fetchSettlements(): Promise<SettlementFeed> {
  try {
    const res = await fetchResilient(`${API_BASE}/api/futures/strip`, {
      cache: "no-store",
      headers,
      timeoutMs: 60_000,
      retries: 0,
    });
    if (!res.ok) return { feedStatus: null, asOf: null, rows: [] };
    // Hard CME-safe gate: settlementFeedFromPayload drops every
    // non-AMS end-of-day feed, including scraped delayed quotes.
    return settlementFeedFromPayload(await res.json());
  } catch {
    return { feedStatus: null, asOf: null, rows: [] };
  }
}

async function fetchSourceHealth(): Promise<{
  counts: SourceHealthCounts | null;
  generatedAt: string | null;
}> {
  try {
    const res = await fetchResilient(`${API_BASE}/api/source-health/summary`, {
      cache: "no-store",
      headers,
      timeoutMs: 60_000,
      retries: 0,
    });
    if (!res.ok) return { counts: null, generatedAt: null };
    const payload = await res.json();
    if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
      return { counts: null, generatedAt: null };
    }
    const obj = payload as Record<string, unknown>;
    const counts =
      obj.counts && typeof obj.counts === "object" && !Array.isArray(obj.counts)
        ? (obj.counts as SourceHealthCounts)
        : null;
    return {
      counts,
      generatedAt: typeof obj.generated_at === "string" ? obj.generated_at : null,
    };
  } catch {
    return { counts: null, generatedAt: null };
  }
}

function eventDate(event: CalendarEvent): Date | null {
  const raw =
    event.release_at ?? event.scheduled_at ?? event.next_release ?? event.release_date ?? null;
  if (!raw) return null;
  const parsed = new Date(raw);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

function eventName(event: CalendarEvent): string {
  if (event.report) return event.report;
  if (event.title) return event.title;
  if (event.report_type) {
    return event.report_type
      .split("_")
      .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
      .join(" ");
  }
  return "Report";
}

function countdownLabel(event: CalendarEvent): string {
  if (typeof event.days_until === "number") {
    if (event.is_today || event.days_until === 0) return "Today";
    if (event.days_until < 0) {
      const past = -event.days_until;
      return `Released ${past} day${past === 1 ? "" : "s"} ago`;
    }
    if (event.days_until === 1) return "Tomorrow";
    return `in ${event.days_until} days`;
  }
  const date = eventDate(event);
  if (!date) return "No date scheduled";
  const diffMs = date.getTime() - Date.now();
  if (diffMs < 0) {
    const pastDays = Math.floor(-diffMs / 86_400_000);
    return pastDays === 0 ? "Released today" : `Released ${pastDays} day${pastDays === 1 ? "" : "s"} ago`;
  }
  const days = Math.floor(diffMs / 86_400_000);
  const hours = Math.floor((diffMs % 86_400_000) / 3_600_000);
  if (days === 0) {
    if (hours === 0) return "Releasing within the hour";
    return `in ${hours} hour${hours === 1 ? "" : "s"}`;
  }
  return `in ${days} day${days === 1 ? "" : "s"}${hours > 0 ? ` ${hours}h` : ""}`;
}

function dateLabel(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return raw;
  return parsed.toLocaleDateString("en-CA", {
    timeZone: "America/Toronto",
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function countOrDash(value: number | null | undefined): string {
  return typeof value === "number" ? String(value) : "-";
}

function SectionHeader({
  eyebrow,
  title,
  href,
  linkLabel,
}: {
  eyebrow: string;
  title: string;
  href: string;
  linkLabel: string;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <p className="text-xs font-bold uppercase tracking-[0.16em] text-field-700">{eyebrow}</p>
        <h2 className="mt-1 font-serif text-2xl tracking-tight text-field-900">{title}</h2>
      </div>
      <Link
        href={href}
        className="inline-flex rounded-full border border-field-800/25 bg-cream px-4 py-2 text-sm font-semibold text-field-900 transition hover:border-field-700 hover:bg-field-50"
      >
        {linkLabel} →
      </Link>
    </div>
  );
}

export default async function TodayPage() {
  const [bids, basisRows, calendarEvents, settlements, sourceHealth] = await Promise.all([
    fetchBestBids(),
    fetchBasis(),
    fetchCalendar(),
    SHOW_FUTURES ? fetchSettlements() : Promise.resolve({ feedStatus: null, asOf: null, rows: [] }),
    fetchSourceHealth(),
  ]);

  const todayLabel = new Date().toLocaleDateString("en-CA", {
    timeZone: "America/Toronto",
    weekday: "long",
    year: "numeric",
    month: "long",
    day: "numeric",
  });

  const sortedEvents = [...calendarEvents].sort((a, b) => {
    const da = eventDate(a)?.getTime();
    const db = eventDate(b)?.getTime();
    if (da == null && db == null) return 0;
    if (da == null) return 1;
    if (db == null) return -1;
    return da - db;
  });
  const nextEvent = sortedEvents.find((event) => {
    if (typeof event.days_until === "number") return event.days_until >= 0;
    const date = eventDate(event);
    return date != null && date.getTime() >= Date.now();
  });

  const basisByCurrency = ["CAD", "USD", ""].map((currency) => ({
    currency,
    rows: basisRows
      .filter((row) => (row.currency ?? "").trim().toUpperCase() === currency)
      .slice(0, 3),
  })).filter((group) => group.rows.length > 0);
  const counts = sourceHealth.counts;
  const settlementDate = dateLabel(settlements.asOf);

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 sm:py-10">
      <section className="relative overflow-hidden rounded-[2rem] bg-field-900 px-5 py-8 text-cream shadow-lift sm:px-8 sm:py-10">
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">GrainBids / Today</p>
        <h1 className="mt-3 max-w-2xl font-serif text-4xl leading-[1.05] tracking-tight sm:text-5xl">
          Cash bids, basis and the next report.
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-cream/80 sm:text-base">
          {todayLabel}. Top cash bid per commodity and currency, the strongest corn
          basis{SHOW_FUTURES ? ", the next scheduled release, and prior-day settlements only" : " and the next scheduled release"}.
        </p>
        <dl className="mt-6 grid gap-3 sm:grid-cols-4">
          <div className="rounded-card border border-cream/15 bg-cream/[0.06] p-4">
            <dt className="text-xs uppercase tracking-wide text-cream/65">Top bids shown</dt>
            <dd className="mt-1 font-serif text-3xl">{bids.length}</dd>
          </div>
          <div className="rounded-card border border-cream/15 bg-cream/[0.06] p-4">
            <dt className="text-xs uppercase tracking-wide text-cream/65">Corn basis rows</dt>
            <dd className="mt-1 font-serif text-3xl">{basisRows.length}</dd>
          </div>
          <div className="rounded-card border border-cream/15 bg-cream/[0.06] p-4">
            <dt className="text-xs uppercase tracking-wide text-cream/65">Next report</dt>
            <dd className="mt-1 font-serif text-2xl">{nextEvent ? countdownLabel(nextEvent) : "-"}</dd>
          </div>
          <div className="rounded-card border border-cream/15 bg-cream/[0.06] p-4">
            <dt className="text-xs uppercase tracking-wide text-cream/65">Sources live</dt>
            <dd className="mt-1 font-serif text-3xl">
              {countOrDash(counts?.live)}
              <span className="text-lg text-cream/65"> / {countOrDash(counts?.total)}</span>
            </dd>
          </div>
        </dl>
      </section>

      <div className="mt-6 grid items-start gap-6 lg:grid-cols-2">
        <section className="rounded-card border border-field-900/10 bg-cream p-5 shadow-card sm:p-6">
          <SectionHeader
            eyebrow="Cash first"
            title="Top best bids"
            href="/best-bids"
            linkLabel="Search best bids"
          />
          <p className="mt-2 text-sm leading-6 text-field-900/60">
            Highest cash bid found for each commodity and currency. Delivery month is
            shown on every row; CAD and USD are never ranked together.
          </p>
          {bids.length === 0 ? (
            <p className="mt-4 rounded-card bg-field-50 p-4 text-sm text-field-900/60">
              No eligible company bids are available right now. Nothing is estimated or
              filled in.
            </p>
          ) : (
            <ol className="mt-4 divide-y divide-field-900/5">
              {bids.map((row, index) => {
                const currency = displayCurrency(row);
                const captured = dateLabel(row.captured_at ?? row.quote_date);
                return (
                  <li
                    key={`${row.company_name}-${row.location}-${row.commodity_name}-${row.currency}-${index}`}
                    className="flex items-start gap-3 py-3"
                  >
                    <span
                      aria-hidden
                      className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-bold tabular-nums ${
                        index === 0 ? "bg-wheat text-field-900" : "bg-field-50 text-field-700"
                      }`}
                    >
                      {index + 1}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold text-field-900">
                        {buyerLocationLabel(row).replace(" · ", " – ")}
                      </p>
                      <p className="mt-0.5 text-xs leading-5 text-field-900/55">
                        {row.commodity_name ?? row.commodity ?? "Grain"}
                        {row.delivery_label ?? row.delivery_month
                          ? ` · ${row.delivery_label ?? row.delivery_month} delivery`
                          : ""}
                        {row.futures_month ? ` | Futures: ${row.futures_month}` : ""}
                        {captured ? ` · captured ${captured}` : ""}
                      </p>
                    </div>
                    <div className="shrink-0 text-right">
                      <p className="font-bold tabular-nums text-field-900">
                        {formatCashBu(row.cash_price_bu, currency)}
                      </p>
                      <p className="mt-0.5 text-xs tabular-nums text-field-900/55">
                        {formatBasis(row.basis, currency)}
                      </p>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </section>

        <section className="rounded-card border border-field-900/10 bg-cream p-5 shadow-card sm:p-6">
          <SectionHeader
            eyebrow="Basis snapshot"
            title="Strongest corn basis"
            href="/basis"
            linkLabel="Basis tracker"
          />
          <p className="mt-2 text-sm leading-6 text-field-900/60">
            Latest ranked corn basis by currency. Futures month is the contract
            reference; no futures quote is shown.
          </p>
          {basisByCurrency.length === 0 ? (
            <p className="mt-4 rounded-card bg-field-50 p-4 text-sm text-field-900/60">
              No ranked corn basis is available right now.
            </p>
          ) : (
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              {basisByCurrency.map((group) => (
                <div key={group.currency || "unknown"}>
                  <h3 className="text-xs font-bold uppercase tracking-[0.14em] text-field-700">
                    {group.currency || "Currency not recorded"}
                  </h3>
                  <ol className="mt-2 divide-y divide-field-900/5">
                    {group.rows.map((row, index) => (
                      <li key={`${group.currency}-${row.location}-${index}`} className="py-3">
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <p className="font-semibold text-field-900">{row.location ?? "-"}</p>
                            <p className="mt-0.5 text-xs leading-5 text-field-900/55">
                              {row.delivery_label ?? "Delivery on board"}
                              {row.futures_month ? ` | Futures: ${row.futures_month}` : ""}
                              {row.quote_date ? ` · ${dateLabel(row.quote_date)}` : ""}
                            </p>
                          </div>
                          <div className="shrink-0 text-right">
                            <p className="font-bold tabular-nums text-field-900">
                              {formatCashBu(row.cash_price_bu, group.currency)}
                            </p>
                            <p className="mt-0.5 text-xs tabular-nums text-field-900/55">
                              {formatBasis(row.basis, group.currency)}
                            </p>
                          </div>
                        </div>
                      </li>
                    ))}
                  </ol>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <div className="mt-6 grid items-start gap-6 lg:grid-cols-2">
        <section className="rounded-card border border-field-900/10 bg-cream p-5 shadow-card sm:p-6">
          <SectionHeader
            eyebrow="Report calendar"
            title="Next report release"
            href="/calendar"
            linkLabel="Full calendar"
          />
          {!nextEvent ? (
            <p className="mt-4 rounded-card bg-field-50 p-4 text-sm text-field-900/60">
              No upcoming report release is on the calendar.
            </p>
          ) : (
            <div className="mt-4">
              <p className="font-serif text-2xl tracking-tight text-field-900">
                {nextEvent.source_url ? (
                  <a
                    href={nextEvent.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="underline decoration-wheat decoration-2 underline-offset-4 hover:text-field-700"
                  >
                    {eventName(nextEvent)}
                  </a>
                ) : (
                  eventName(nextEvent)
                )}
              </p>
              <p className="mt-2 text-sm text-field-900/65">
                {(() => {
                  const date = eventDate(nextEvent);
                  return date
                    ? date.toLocaleString("en-CA", { timeZone: "America/Toronto" })
                    : "No release date on record";
                })()}
                {nextEvent.release_time_et ? ` (${nextEvent.release_time_et})` : ""}
                {" · "}
                <span className="font-semibold text-field-800">{countdownLabel(nextEvent)}</span>
              </p>
              {nextEvent.description ?? nextEvent.frequency ?? nextEvent.cadence ?? nextEvent.publisher ? (
                <p className="mt-2 text-sm leading-6 text-field-900/55">
                  {nextEvent.description ??
                    nextEvent.frequency ??
                    nextEvent.cadence ??
                    nextEvent.publisher}
                </p>
              ) : null}
            </div>
          )}
        </section>

        {SHOW_FUTURES ? (
        <section className="rounded-card border border-field-900/10 bg-cream p-5 shadow-card sm:p-6">
          <SectionHeader
            eyebrow="Prior-day settlements"
            title="Yesterday's close, labelled"
            href="/futures"
            linkLabel="Futures page"
          />
          <p className="mt-2 text-sm leading-6 text-field-900/60">
            End-of-day settlements in dollars per bushel
            {settlementDate ? ` for ${settlementDate}` : ""}. Delayed futures quotes
            are not shown here.
          </p>
          {settlements.rows.length === 0 ? (
            <p className="mt-4 rounded-card bg-field-50 p-4 text-sm text-field-900/60">
              Prior-day settlements are not available from the settlement feed right
              now, so no futures numbers are shown.
            </p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="min-w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                    <th className="px-2 py-2">Commodity</th>
                    <th className="px-2 py-2">Contract</th>
                    <th className="px-2 py-2 text-right">Settlement</th>
                  </tr>
                </thead>
                <tbody>
                  {settlements.rows.map((row) => (
                    <tr
                      key={`${row.commodity}-${row.contract}`}
                      className="border-b border-field-900/5"
                    >
                      <td className="px-2 py-2 font-medium text-field-900">
                        {row.commodity}
                        {row.exchange ? (
                          <span className="text-field-900/45"> · {row.exchange}</span>
                        ) : null}
                      </td>
                      <td className="px-2 py-2">{row.contract}</td>
                      <td className="px-2 py-2 text-right font-bold tabular-nums text-field-900">
                        {formatSettlement(row)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        ) : null}
      </div>

      <section className="mt-6 rounded-card border border-field-900/10 bg-cream p-5 shadow-card sm:p-6">
        <SectionHeader
          eyebrow="Coverage"
          title="Source health"
          href="/source-health"
          linkLabel="Source details"
        />
        {counts == null ? (
          <p className="mt-4 rounded-card bg-field-50 p-4 text-sm text-field-900/60">
            Source health is not available right now.
          </p>
        ) : (
          <dl className="mt-4 grid gap-3 sm:grid-cols-5">
            {[
              ["Sources tracked", counts.total],
              ["Live", counts.live],
              ["Stale", counts.stale],
              ["Broken", counts.broken],
              ["Unknown", counts.unknown],
            ].map(([label, value]) => (
              <div key={label as string} className="rounded-card bg-field-50 p-4">
                <dt className="text-xs uppercase tracking-wide text-field-900/50">{label}</dt>
                <dd className="mt-1 font-serif text-3xl text-field-900">
                  {countOrDash(value as number | null | undefined)}
                </dd>
              </div>
            ))}
          </dl>
        )}
        {sourceHealth.generatedAt ? (
          <p className="mt-3 text-xs text-field-900/50">
            Checked {dateLabel(sourceHealth.generatedAt) ?? sourceHealth.generatedAt}
          </p>
        ) : null}
      </section>
    </main>
  );
}
