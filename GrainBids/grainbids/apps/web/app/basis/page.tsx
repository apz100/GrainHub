import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { SHOW_FUTURES } from "@/lib/features";
import { filterPlausibleBids, type BidRow } from "../_components/bid-regions";
import {
  companyTownLabel,
  eligibleBasisRows,
  formatBasis,
  formatDate,
  formatMoney,
  groupBasisByCurrency,
  historySeries,
  type BasisApiRow,
} from "../_components/basis-history";
import { BasisBoardClient, BasisHistoryClient } from "./basis-client";

export const metadata = {
  title: "Cash grain basis by Company – Town — GrainBids",
  description:
    "Real cash-bid basis levels across Canada and the U.S., ranked separately in CAD and USD with Company – Town on every row.",
};

const headers = buildApiHeaders();
const COMMODITIES = ["Corn", "Soybeans", "Wheat", "Oats", "Canola", "Barley"] as const;

type TrackerPayload = {
  ranked: BasisApiRow[];
  unranked: BasisApiRow[];
  note: string | null;
  dataQuality: string | null;
};

function normalizeCommodity(value: string | undefined): string {
  const wanted = (value ?? "Corn").trim().toLowerCase();
  return COMMODITIES.find((commodity) => commodity.toLowerCase() === wanted) ?? "Corn";
}

async function fetchTracker(commodity: string): Promise<TrackerPayload | null> {
  try {
    const params = new URLSearchParams({
      commodity,
      latest_per_delivery: "true",
    });
    const response = await fetchResilient(`${API_BASE}/api/basis/tracker?${params}`, {
      cache: "no-store",
      headers,
    });
    if (!response.ok) return null;
    const payload = (await response.json()) as Record<string, unknown>;
    return {
      ranked: Array.isArray(payload.ranked) ? (payload.ranked as BasisApiRow[]) : [],
      unranked: Array.isArray(payload.unranked) ? (payload.unranked as BasisApiRow[]) : [],
      note: typeof payload.note === "string" ? payload.note : null,
      dataQuality: typeof payload.data_quality === "string" ? payload.data_quality : null,
    };
  } catch {
    return null;
  }
}

async function fetchBasisHistory(
  commodity: string,
  locationIds: string[],
): Promise<BasisApiRow[] | null> {
  if (locationIds.length === 0) return [];
  try {
    const params = new URLSearchParams({
      commodity,
      location_ids: locationIds.join(","),
      limit: "180",
      recent: "true",
    });
    const response = await fetchResilient(`${API_BASE}/api/basis/history?${params}`, {
      cache: "no-store",
      headers,
    });
    if (!response.ok) return null;
    const payload = (await response.json()) as Record<string, unknown>;
    return Array.isArray(payload.rows) ? (payload.rows as BasisApiRow[]) : [];
  } catch {
    return null;
  }
}

export default async function BasisPage({
  searchParams,
}: {
  searchParams?: { commodity?: string };
}) {
  const commodity = normalizeCommodity(searchParams?.commodity);
  const tracker = await fetchTracker(commodity);
  const ranked = tracker?.ranked ?? [];
  const eligible = eligibleBasisRows(ranked);
  const groups = groupBasisByCurrency(eligible);
  const companies = new Set(eligible.map((row) => row.company)).size;
  const deliveryPoints = new Set(eligible.map((row) => row.label)).size;
  const latestQuote = eligible
    .map((row) => row.quote_date)
    .filter(Boolean)
    .sort()
    .at(-1);
  const excludedRanked = Math.max(0, ranked.length - eligible.length);

  const historyLocationIds = [
    ...new Set(
      groups.flatMap((group) =>
        group.rows
          .map((row) => row.location_id)
          .filter((id): id is string => Boolean(id))
          .slice(0, 3),
      ),
    ),
  ].slice(0, 6);
  const historyRows = tracker ? await fetchBasisHistory(commodity, historyLocationIds) : null;
  const cadHistory = historySeries(historyRows ?? [], "basis", "CAD");
  const usdHistory = historySeries(historyRows ?? [], "basis", "USD");

  const unranked = filterPlausibleBids(
    (tracker?.unranked ?? []) as BidRow[],
    (tracker?.unranked ?? []) as BidRow[],
  ) as BasisApiRow[];
  const unrankedShown = unranked
    .filter(
      (row) =>
        (row.price_kind ?? "cash_bid") === "cash_bid" &&
        (row.currency === "CAD" || row.currency === "USD") &&
        companyTownLabel(row),
    )
    .slice(0, 50);

  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 sm:py-10">
      <section className="overflow-hidden rounded-[2rem] bg-gradient-to-br from-field-900 to-field-800 text-cream shadow-lift">
        <div className="grid gap-8 p-6 sm:p-10 lg:grid-cols-[minmax(0,1.35fr)_minmax(300px,0.65fr)]">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">
              GrainBids / Basis
            </p>
            <h1 className="mt-2 font-serif text-4xl leading-tight tracking-tight sm:text-5xl">
              Where basis is strongest.
            </h1>
            <p className="mt-4 max-w-2xl text-base leading-7 text-cream/80">
              Basis is the local premium or discount built into a real cash bid. Every row
              below is Company – Town, with the cash price beside it. CAD and USD boards are
              ranked separately — never converted, averaged, or blended.
            </p>
            <nav className="mt-6 flex flex-wrap gap-2" aria-label="Commodity">
              {COMMODITIES.map((option) => (
                <Link
                  key={option}
                  href={`/basis?commodity=${encodeURIComponent(option)}`}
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
          </div>

          <div className="grid content-start gap-3 sm:grid-cols-3 lg:grid-cols-1">
            <div className="rounded-card border border-cream/15 bg-cream/[0.07] p-4">
              <p className="text-3xl font-bold tabular-nums">{eligible.length}</p>
              <p className="mt-1 text-sm text-cream/70">
                {commodity.toLowerCase()} bids with a computable basis
              </p>
            </div>
            <div className="rounded-card border border-cream/15 bg-cream/[0.07] p-4">
              <p className="text-3xl font-bold tabular-nums">{companies}</p>
              <p className="mt-1 text-sm text-cream/70">
                companies · {deliveryPoints} delivery points
              </p>
            </div>
            <div className="rounded-card border border-cream/15 bg-cream/[0.07] p-4">
              <p className="text-lg font-bold">{latestQuote ? formatDate(latestQuote) : "—"}</p>
              <p className="mt-1 text-sm text-cream/70">latest quote on this board</p>
            </div>
          </div>
        </div>

        {groups.length ? (
          <div className="grid border-t border-cream/10 md:grid-cols-2">
            {groups.map((group) => (
              <div key={group.currency} className="border-cream/10 p-6 first:border-b md:first:border-b-0 md:first:border-r sm:px-10">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-wheat">
                  Strongest {group.currency}
                </p>
                <div className="mt-2 flex flex-wrap items-end justify-between gap-3">
                  <p className="font-semibold">{group.strongest?.label ?? "—"}</p>
                  <p className="text-2xl font-bold tabular-nums">
                    {formatBasis(group.strongest?.basis, group.currency)}
                  </p>
                </div>
                <p className="mt-1 text-sm text-cream/65">
                  Cash {formatMoney(group.strongest?.cash_price_bu, group.currency)} · median{" "}
                  {formatBasis(group.medianBasis, group.currency)} · weakest{" "}
                  {formatBasis(group.weakest?.basis, group.currency)}
                </p>
              </div>
            ))}
          </div>
        ) : null}
      </section>

      {!tracker ? (
        <section className="mt-6 rounded-card border border-brass/50 bg-wheat/15 p-6 shadow-card">
          <h2 className="font-serif text-2xl tracking-tight text-field-900">
            Basis board unavailable right now
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-field-900">
            The live bid service did not answer, so no basis numbers are shown rather than
            presenting stale or invented values. Try again in a moment, or search the current
            cash board.
          </p>
          <Link href="/best-bids" className="gb-btn-primary mt-4">
            Search best bids
          </Link>
        </section>
      ) : eligible.length === 0 ? (
        <section className="mt-6 rounded-card border border-field-900/10 bg-cream p-6 shadow-card">
          <h2 className="font-serif text-2xl tracking-tight text-field-900">
            No eligible {commodity.toLowerCase()} basis bids yet
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-field-900/65">
            A row needs a real standing cash bid, a proven Company – Town, a known CAD or USD
            currency, and a computable basis. Regional averages and rows that fail those
            checks are not dressed up as company bids.
          </p>
        </section>
      ) : (
        <section className="mt-6" aria-label={`${commodity} basis board`}>
          <BasisBoardClient groups={groups} commodity={commodity} />
        </section>
      )}

      <section className="mt-6 rounded-card border border-field-900/10 bg-cream p-5 shadow-card sm:p-7">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="gb-eyebrow">Basis history</p>
            <h2 className="mt-1 font-serif text-3xl tracking-tight text-field-900">
              How the strongest bids got here
            </h2>
          </div>
          <Link
            href={`/history?commodity=${encodeURIComponent(commodity)}`}
            className="text-sm font-bold text-field-700 hover:underline"
          >
            Open full price history →
          </Link>
        </div>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-field-900/60">
          Recent basis for up to three leading delivery points in each currency. Only the
          futures month is published with a bid; futures prices are not shown on this page.
        </p>
        <div className="mt-4">
          {historyRows === null && tracker ? (
            <p className="rounded-card border border-brass/50 bg-wheat/15 p-4 text-sm leading-6 text-field-900">
              The current board loaded, but basis history did not answer. The chart is left
              blank rather than filled with estimated points.
            </p>
          ) : (
            <BasisHistoryClient
              commodity={commodity}
              cadSeries={cadHistory.series}
              usdSeries={usdHistory.series}
              cadHidden={cadHistory.hiddenCount}
              usdHidden={usdHistory.hiddenCount}
            />
          )}
        </div>
      </section>

      {tracker && (unrankedShown.length > 0 || excludedRanked > 0) ? (
        <details className="gb-faq mt-6">
          <summary>
            <span>Rows held off the ranked board</span>
            <span aria-hidden className="text-field-700">＋</span>
          </summary>
          <div className="border-t border-field-900/5 px-5 py-5">
            <p className="max-w-3xl text-sm leading-6 text-field-900/60">
              {excludedRanked > 0
                ? `${excludedRanked} ranked-source row${excludedRanked === 1 ? " was" : "s were"} held off because the company/town, currency, price kind, or plausibility could not be proven for public display. `
                : ""}
              Bids without a computable basis are listed with their reason instead of being
              silently dropped.
            </p>
            {unrankedShown.length ? (
              <div className="mt-4 overflow-x-auto">
                <table className="min-w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                      <th className="px-2 py-2">Company – Town</th>
                      <th className="px-2 py-2">Delivery</th>
                      <th className="px-2 py-2 text-right">Cash</th>
                      <th className="px-2 py-2">Why no basis</th>
                      <th className="px-2 py-2">Quote</th>
                    </tr>
                  </thead>
                  <tbody>
                    {unrankedShown.map((row, index) => (
                      <tr
                        key={`${row.id ?? companyTownLabel(row)}-${index}`}
                        className="border-b border-field-900/5"
                      >
                        <td className="px-2 py-2 font-semibold text-field-900">
                          {companyTownLabel(row)}
                        </td>
                        <td className="px-2 py-2">
                          {row.delivery_label ?? row.delivery_month ?? "—"}
                          {row.futures_month ? ` | Futures: ${row.futures_month}` : ""}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums">
                          {formatMoney(row.cash_price_bu, row.currency)}
                        </td>
                        <td className="px-2 py-2 text-field-900/60">
                          {row.missing_reason ?? "Basis could not be computed from the captured bid."}
                        </td>
                        <td className="px-2 py-2">{formatDate(row.quote_date)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </div>
        </details>
      ) : null}

      <section className="mt-6 grid gap-4 md:grid-cols-3">
        {[
          {
            title: "Search bids near you",
            body: "Rank real Company – Town cash bids by haul radius, delivery month, cash price, or basis.",
            href: "/best-bids",
            cta: "Open best bids",
          },
          {
            title: "Cash and basis history",
            body: "See how captured bids moved over 30 to 365 days, separately in CAD and USD.",
            href: `/history?commodity=${encodeURIComponent(commodity)}`,
            cta: "Open history",
          },
          ...(SHOW_FUTURES ? [{
            title: "Futures settlements",
            body: "Prior-day settlement context, labelled by trade date — kept separate from the cash board.",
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

      {tracker?.dataQuality ? (
        <p className="mt-5 text-xs leading-5 text-field-900/45">{tracker.dataQuality}</p>
      ) : null}
    </main>
  );
}
