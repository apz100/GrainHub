import Link from "next/link";

import {
  basisMoversByCommodity,
  displayCurrency,
  monthYearLabel,
  type BidRow,
} from "../_components/bid-regions";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import {
  boardStats,
  commoditySnapshots,
  deliveryMonthBoard,
  eligibleMarketRows,
  marketLabel,
  regionalBoards,
  type CurrencySnapshot,
} from "./market-board";

export const metadata = {
  title: "Market — today's cash grain bids | GrainBids",
  description:
    "Today's cash grain market across Canada and the U.S.: top bids by commodity and region, where basis moved most, and the board by delivery month. Real company bids, Company – Town on every row.",
};

/**
 * Market (/bids) — the whole-board view.
 *
 * Identity (Adam, 2026-12-16): build out the pages the homepage and
 * header buttons land on. "Market" used to re-export the account
 * dashboard, so it had no identity of its own. This page is the
 * market at a glance — commodity snapshot, basis movers, regional
 * top bids, delivery-month board — while /best-bids stays the
 * radius search and /dashboard stays the signed-in workspace.
 *
 * Data: fresh preview pools per commodity in CAD and USD (never
 * ranked raw against each other), plus a basis-change pool for
 * movers. Every displayed row passes the homepage rules via
 * eligibleMarketRows: real company bid, Company – Town, plausible
 * cash, no averages, no North Gower featuring.
 */

const headers = buildApiHeaders();
const COMMODITIES = ["Corn", "Soybeans", "Wheat", "Oats", "Canola", "Barley"];
const MOVER_COMMODITIES = ["Corn", "Soybeans", "Wheat"];

async function fetchRows(params: string, sort: string, limit: number): Promise<BidRow[] | null> {
  try {
    const res = await fetchResilient(
      `${API_BASE}/api/normalized-prices/preview?${params}&sort=${sort}&limit=${limit}`,
      { cache: "no-store", headers }
    );
    if (!res.ok) return null;
    const payload = (await res.json()) as Record<string, unknown> | unknown[];
    const rows = Array.isArray(payload)
      ? payload
      : Array.isArray(payload.rows)
        ? payload.rows
        : [];
    return rows as BidRow[];
  } catch {
    return null;
  }
}

async function fetchMarketBoard(): Promise<{ rows: BidRow[]; failed: boolean }> {
  const [cad, usd, movers] = await Promise.all([
    Promise.all(
      COMMODITIES.map((c) =>
        fetchRows(`commodity=${encodeURIComponent(c)}&currency=CAD`, "cash_bu_desc", 150)
      )
    ),
    Promise.all(
      COMMODITIES.map((c) =>
        fetchRows(`commodity=${encodeURIComponent(c)}&currency=USD`, "cash_bu_desc", 150)
      )
    ),
    Promise.all(
      MOVER_COMMODITIES.map((c) =>
        fetchRows(`commodity=${encodeURIComponent(c)}`, "basis_change_desc", 60)
      )
    ),
  ]);
  const pools = [...cad, ...usd, ...movers];
  return {
    rows: eligibleMarketRows(pools.flatMap((r) => r ?? [])),
    failed: pools.every((r) => r === null),
  };
}

function money(value: number | null | undefined): string {
  return value == null || Number.isNaN(value) ? "—" : `$${value.toFixed(2)}`;
}

function basisText(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "Basis —";
  return `${value >= 0 ? "+" : ""}${value.toFixed(2)} basis`;
}

function deliveryText(row: BidRow): string | null {
  const month = monthYearLabel(row.delivery_label ?? row.delivery_month);
  return month ? `${month} delivery` : null;
}

function capturedText(raw?: string | null): string | null {
  if (!raw) return null;
  const date = new Date(raw);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleDateString("en-CA", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "America/Toronto",
  });
}

function Price({ row, size = "lg" }: { row: BidRow; size?: "lg" | "md" }) {
  return (
    <span className="text-right">
      <span
        className={`block font-bold tabular-nums leading-tight text-field-900 ${
          size === "lg" ? "text-xl" : "text-base"
        }`}
      >
        {money(row.cash_price_bu)}
        <span className="ml-1 text-xs font-semibold text-ink/50">
          /bu{displayCurrency(row) ? ` ${displayCurrency(row)}` : ""}
        </span>
      </span>
      <span
        className={`mt-0.5 block text-sm font-semibold tabular-nums ${
          row.basis != null && row.basis >= 0 ? "text-field-700" : "text-ink/55"
        }`}
      >
        {basisText(row.basis)}
      </span>
    </span>
  );
}

function CurrencyLine({
  label,
  snapshot,
}: {
  label: string;
  snapshot: CurrencySnapshot | null;
}) {
  if (!snapshot) {
    return (
      <div className="flex items-center justify-between gap-3 py-3">
        <p className="text-sm font-semibold text-field-900">{label}</p>
        <p className="text-sm text-ink/50">No fresh bids on the board</p>
      </div>
    );
  }
  const delivery = deliveryText(snapshot.top);
  return (
    <div className="py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-field-700">
            {label} · top bid
          </p>
          <p className="mt-1 truncate font-semibold text-field-900">
            {marketLabel(snapshot.top)}
          </p>
          <p className="mt-0.5 text-xs text-ink/55">
            {[delivery, `${snapshot.count} bids`].filter(Boolean).join(" · ")}
          </p>
        </div>
        <Price row={snapshot.top} />
      </div>
      <p className="mt-2 text-xs tabular-nums text-ink/55">
        Median {money(snapshot.medianCash)}/bu {snapshot.currency}
        {snapshot.medianBasis != null
          ? ` · median ${basisText(snapshot.medianBasis)}`
          : ""}
      </p>
    </div>
  );
}

export default async function MarketPage() {
  const { rows, failed } = await fetchMarketBoard();
  const stats = boardStats(rows);
  const snapshots = commoditySnapshots(rows);
  const moverGroups = basisMoversByCommodity(rows);
  const regions = regionalBoards(rows);
  const months = deliveryMonthBoard(rows);
  const latest = capturedText(stats.latestCapture);

  const statTiles = [
    { term: stats.companies.toLocaleString("en-US"), detail: "grain companies" },
    { term: stats.deliveryPoints.toLocaleString("en-US"), detail: "delivery points" },
    { term: stats.bids.toLocaleString("en-US"), detail: "bids on this board" },
    { term: stats.regions.toLocaleString("en-US"), detail: "regions with bids" },
  ];

  return (
    <main className="mx-auto w-full max-w-7xl px-4 pb-14 sm:px-6">
      {/* Market identity hero */}
      <section className="relative mt-4 overflow-hidden rounded-[2rem] bg-field-900 text-cream shadow-lift sm:mt-8">
        <svg
          aria-hidden="true"
          viewBox="0 0 1200 420"
          preserveAspectRatio="none"
          className="pointer-events-none absolute inset-0 h-full w-full opacity-25"
        >
          <path d="M-40 420 C 260 300, 520 340, 1240 190 L1240 420 Z" fill="#3f6b3a" />
          <path d="M-40 420 C 320 350, 640 380, 1240 270 L1240 420 Z" fill="#b88b2a" opacity="0.55" />
          <circle cx="1040" cy="84" r="44" fill="#d9b45d" opacity="0.85" />
        </svg>
        <div className="relative px-5 py-8 sm:px-10 sm:py-12">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-wheat">Market</p>
          <h1 className="mt-3 max-w-2xl font-serif text-4xl leading-[1.05] tracking-tight sm:text-5xl">
            Today&apos;s cash market, at a glance.
          </h1>
          <p className="mt-4 max-w-2xl text-base leading-7 text-cream/80">
            Top bids by commodity and region, where basis moved most, and the board by
            delivery month — Canada and the U.S. in one place. Every price is a real
            company bid, Company – Town on every row.
          </p>
          <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
            <Link href="/best-bids" className="gb-btn-brass">
              Search bids near you
            </Link>
            <Link
              href="/research/daily"
              className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-cream/40 px-6 py-3 text-sm font-semibold text-cream transition hover:border-cream hover:bg-cream/10"
            >
              Free daily report
            </Link>
          </div>
          {rows.length > 0 ? (
            <>
              <dl className="mt-8 grid grid-cols-2 gap-3 lg:grid-cols-4">
                {statTiles.map((tile) => (
                  <div
                    key={tile.detail}
                    className="rounded-card border border-cream/15 bg-cream/10 px-4 py-3 backdrop-blur"
                  >
                    <dt className="font-serif text-2xl tabular-nums tracking-tight">
                      {tile.term}
                    </dt>
                    <dd className="mt-0.5 text-xs text-cream/70">{tile.detail}</dd>
                  </div>
                ))}
              </dl>
              <p className="mt-3 flex items-center gap-1.5 text-xs text-cream/65">
                <span className="h-1.5 w-1.5 rounded-full bg-wheat" aria-hidden="true" />
                Live board{latest ? ` · latest bids captured ${latest}` : ""} · CAD and USD
                labelled, never converted
              </p>
            </>
          ) : null}
        </div>
      </section>

      {failed || rows.length === 0 ? (
        <section className="gb-card mt-8 p-6 text-sm leading-6 text-ink/70">
          <h2 className="font-serif text-2xl tracking-tight text-field-900">
            The board is waking up
          </h2>
          <p className="mt-2 max-w-2xl">
            {failed
              ? "Prices could not load — the API may be waking up, and first load can take up to a minute. Nothing is shown until real bids respond."
              : "No fresh company bids are on the board right now. Nothing is shown until a real source provides them."}
          </p>
          <Link href="/bids" className="mt-4 inline-block font-semibold text-field-700 underline-offset-4 hover:underline">
            Retry the market board →
          </Link>
        </section>
      ) : (
        <>
          {/* Commodity snapshot */}
          <section aria-labelledby="snapshot-heading" className="mt-10 sm:mt-12">
            <p className="gb-eyebrow">Commodity snapshot</p>
            <h2
              id="snapshot-heading"
              className="mt-2 font-serif text-3xl tracking-tight text-field-900 sm:text-4xl"
            >
              Top bid in Canada, top bid in the U.S.
            </h2>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-ink/65">
              Cash price and basis for the best posted bid in each currency, with the
              median bid underneath so one hot plant never poses as the whole market.
            </p>
            <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {snapshots.map((snapshot) => (
                <article key={snapshot.key} className="gb-card p-5">
                  <h3 className="font-serif text-2xl tracking-tight text-field-900">
                    {snapshot.label}
                  </h3>
                  <div className="mt-1 divide-y divide-black/5">
                    <CurrencyLine label="Canada" snapshot={snapshot.cad} />
                    <CurrencyLine label="United States" snapshot={snapshot.usd} />
                  </div>
                </article>
              ))}
            </div>
          </section>

          {/* Basis movers */}
          {moverGroups.length > 0 ? (
            <section aria-labelledby="movers-heading" className="mt-10 border-t border-field-900/10 pt-10 sm:mt-12">
              <p className="gb-eyebrow">Basis movers</p>
              <h2
                id="movers-heading"
                className="mt-2 font-serif text-3xl tracking-tight text-field-900 sm:text-4xl"
              >
                Where basis moved most.
              </h2>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-ink/65">
                The biggest basis changes since the last board update, one per company —
                the buyers bidding harder, and the ones backing off.
              </p>
              <div className="mt-6 grid gap-4 md:grid-cols-3">
                {moverGroups.map((group) => (
                  <article key={group.commodity} className="gb-card p-5">
                    <h3 className="text-sm font-semibold uppercase tracking-[0.14em] text-field-700">
                      {group.label}
                    </h3>
                    <ul className="mt-3 space-y-3">
                      {group.movers.map((row, idx) => (
                        <li
                          key={row.id ?? `${group.commodity}-${idx}`}
                          className="rounded-card border border-black/5 bg-white p-3 shadow-card"
                        >
                          <div className="flex items-start justify-between gap-3">
                            <div className="min-w-0">
                              <p className="truncate text-sm font-semibold text-field-900">
                                {marketLabel(row)}
                              </p>
                              <p className="mt-0.5 text-xs tabular-nums text-ink/55">
                                {money(row.cash_price_bu)}/bu
                                {displayCurrency(row) ? ` ${displayCurrency(row)}` : ""} ·{" "}
                                {basisText(row.basis)}
                              </p>
                            </div>
                            <span
                              className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-bold tabular-nums ${
                                (row.basis_change ?? 0) >= 0
                                  ? "bg-field-50 text-field-700"
                                  : "bg-red-50 text-red-700"
                              }`}
                            >
                              {(row.basis_change ?? 0) >= 0 ? "▲ +" : "▼ "}
                              {(row.basis_change ?? 0).toFixed(2)}
                            </span>
                          </div>
                        </li>
                      ))}
                    </ul>
                  </article>
                ))}
              </div>
            </section>
          ) : null}

          {/* Regional top bids — every region with real coverage */}
          {regions.length > 0 ? (
            <section aria-labelledby="regions-heading" className="mt-10 border-t border-field-900/10 pt-10 sm:mt-12">
              <p className="gb-eyebrow">Top bids by region</p>
              <h2
                id="regions-heading"
                className="mt-2 font-serif text-3xl tracking-tight text-field-900 sm:text-4xl"
              >
                The best bids on the map.
              </h2>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-ink/65">
                Top three corn, soybean, and wheat bids in every region with fresh
                coverage, in that region&apos;s own currency. Regions appear only when
                real company bids back them.
              </p>
              <div className="mt-6 grid gap-4 lg:grid-cols-2">
                {regions.map(({ region, groups }) => (
                  <article key={region.id} className="gb-card p-5">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <h3 className="font-serif text-2xl tracking-tight text-field-900">
                        {region.label}
                      </h3>
                      <p className="text-xs font-medium text-ink/55">{region.states}</p>
                    </div>
                    <div className="mt-3 space-y-4">
                      {groups.map((group) => (
                        <div key={group.key}>
                          <h4 className="text-xs font-semibold uppercase tracking-[0.14em] text-field-700">
                            {group.label} · {group.currency}
                          </h4>
                          <ul className="mt-1 divide-y divide-black/5">
                            {group.top.map((row, idx) => (
                              <li
                                key={row.id ?? `${region.id}-${group.key}-${idx}`}
                                className="flex items-center justify-between gap-3 py-2.5"
                              >
                                <p className="min-w-0 truncate text-sm font-semibold text-field-900">
                                  <span className="mr-2 inline-flex h-6 w-6 items-center justify-center rounded-full bg-field-50 text-[11px] font-bold tabular-nums text-field-700">
                                    {idx + 1}
                                  </span>
                                  {marketLabel(row)}
                                </p>
                                <Price row={row} size="md" />
                              </li>
                            ))}
                          </ul>
                        </div>
                      ))}
                    </div>
                  </article>
                ))}
              </div>
            </section>
          ) : null}

          {/* Delivery-month board */}
          {months.length > 0 ? (
            <section aria-labelledby="months-heading" className="mt-10 border-t border-field-900/10 pt-10 sm:mt-12">
              <p className="gb-eyebrow">Delivery months</p>
              <h2
                id="months-heading"
                className="mt-2 font-serif text-3xl tracking-tight text-field-900 sm:text-4xl"
              >
                When the board wants your grain.
              </h2>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-ink/65">
                Bids posted by delivery month, with the best corn, soybean, and wheat bid
                in each — so carrying grain to a later month is a priced decision, not a
                guess.
              </p>
              <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {months.map((month) => (
                  <article key={month.month} className="gb-card p-5">
                    <div className="flex items-baseline justify-between gap-2">
                      <h3 className="font-serif text-xl tracking-tight text-field-900">
                        {month.month}
                      </h3>
                      <p className="text-xs font-semibold tabular-nums text-ink/55">
                        {month.count.toLocaleString("en-US")} bids
                      </p>
                    </div>
                    <ul className="mt-2 divide-y divide-black/5">
                      {month.tops.map(({ key, label, row }) => (
                        <li key={key} className="flex items-center justify-between gap-3 py-2.5">
                          <div className="min-w-0">
                            <p className="text-sm font-semibold text-field-900">{label}</p>
                            <p className="truncate text-xs text-ink/55">{marketLabel(row)}</p>
                          </div>
                          <Price row={row} size="md" />
                        </li>
                      ))}
                    </ul>
                  </article>
                ))}
              </div>
            </section>
          ) : null}

          {/* Next steps */}
          <section className="gb-band mt-10 sm:mt-12" aria-labelledby="market-next-heading">
            <p className="gb-eyebrow">Put the market to work</p>
            <h2
              id="market-next-heading"
              className="mt-2 font-serif text-3xl tracking-tight text-field-900"
            >
              From the whole board to your farm gate.
            </h2>
            <div className="mt-6 grid gap-4 md:grid-cols-3">
              {[
                {
                  href: "/best-bids",
                  title: "Search by radius",
                  body: "Enter your location and haul radius — top bids grouped by delivery month, save searches, get price alerts.",
                },
                {
                  href: "/companies",
                  title: "Every buyer we track",
                  body: "The full company list behind this board, with delivery points across Canada and the U.S.",
                },
                {
                  href: "/research/vessel-flows",
                  title: "GrainTracker",
                  body: "Vessel and rail movements against local stocks — the supply and demand picture behind the bid.",
                },
              ].map((card) => (
                <Link key={card.href} href={card.href} className="gb-card-link block p-5">
                  <h3 className="font-semibold text-field-900">{card.title}</h3>
                  <p className="mt-1.5 text-sm leading-6 text-ink/65">{card.body}</p>
                  <p className="mt-3 text-sm font-semibold text-field-700">Open →</p>
                </Link>
              ))}
            </div>
            <p className="mt-6 text-xs leading-5 text-ink/50">
              Bids come from public elevator and processor boards, checked twice a day.
              Counts are the bids on this board, not a claim about every elevator in
              North America. Confirm the bid with the buyer before hauling.
            </p>
          </section>
        </>
      )}
    </main>
  );
}
