import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { SHOW_FUTURES } from "@/lib/features";

const headers = buildApiHeaders();

// Futures page = prior-day settlement only (Adam, 2026-12-16).
// CME-safe display: end-of-day settlements from the USDA AMS daily
// reports, labelled with the settlement date. No live, intraday, or
// delayed scraped quotes are shown here — the API flag
// settlements_only=true guarantees the AMS path, and this page
// refuses to render prices if the feed ever reports anything else.

type FuturesContract = {
  symbol?: string | null;
  contract_month?: string | null;
  price?: number | null;
  settle?: number | null;
  as_of?: string | null;
};

type FuturesStrip = {
  commodity?: string | null;
  exchange?: string | null;
  unit?: string | null;
  currency?: string | null;
  contracts?: FuturesContract[];
};

type StripPayload = {
  available?: boolean;
  feed_status?: string;
  delay?: string;
  as_of?: string | null;
  commodities?: FuturesStrip[];
};

async function fetchSettlements(): Promise<StripPayload | null> {
  try {
    const res = await fetch(`${API_BASE}/api/futures/strip?settlements_only=true`, {
      cache: "no-store",
      headers,
    });
    if (!res.ok) return null;
    return (await res.json()) as StripPayload;
  } catch {
    return null;
  }
}

// Settlements arrive in cents/bushel; display dollars/bu (Adam,
// 2026-12-16). Meal ($/short ton) and oil ($/lb) keep quoted units.
function displayUnit(unit?: string | null): string {
  if (unit === "cents/bushel") return "$/bu";
  if (unit === "cents/pound") return "$/lb";
  return unit ?? "$/bu";
}

function formatSettle(value: number | null | undefined, unit?: string | null): string {
  if (value == null || Number.isNaN(value)) return "—";
  const scaled = unit === "cents/bushel" || unit === "cents/pound" ? value / 100 : value;
  return `$${scaled.toFixed(2)}`;
}

function formatDate(iso?: string | null): string | null {
  if (!iso) return null;
  const d = new Date(`${iso}T12:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-CA", {
    weekday: "long",
    year: "numeric",
    month: "long",
    day: "numeric",
  });
}

function pricedContracts(strip: FuturesStrip): FuturesContract[] {
  return (strip.contracts ?? []).filter((c) => c.settle != null || c.price != null);
}

export default async function FuturesPage() {
  // Hidden for now (Adam, 2026-12-28; CME display rules change
  // Jan 1, 2027). Direct visits get a plain notice, no prices;
  // flip SHOW_FUTURES in lib/features.ts to restore this page.
  if (!SHOW_FUTURES) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-6">
        <p className="gb-eyebrow">Futures</p>
        <h1 className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl">
          Futures are paused for now.
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-ink/70">
          Cash bids and basis are live as usual — start with{" "}
          <Link href="/best-bids" className="font-semibold underline">
            best bids near you
          </Link>{" "}
          or the{" "}
          <Link href="/bids" className="font-semibold underline">
            market board
          </Link>
          .
        </p>
      </main>
    );
  }
  const payload = await fetchSettlements();
  // CME-safe gate: only render prices from the AMS end-of-day path.
  const settlementFeed = payload?.feed_status === "ams_eod";
  const strips = settlementFeed ? payload?.commodities ?? [] : [];
  const priced = strips
    .map((s) => ({ strip: s, contracts: pricedContracts(s) }))
    .filter((s) => s.contracts.length > 0);
  const unpriced = strips.filter((s) => pricedContracts(s).length === 0);
  const settleDate = formatDate(payload?.as_of);

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <section className="rounded-card bg-field-900 px-6 py-8 text-cream shadow-card sm:px-10 sm:py-10">
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-wheat">
          Futures · Prior-day settlement
        </p>
        <h1 className="mt-2 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
          Yesterday&apos;s close, labelled.
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-cream/80 sm:text-base">
          End-of-day futures settlements from the previous trading day — the
          reference behind every cash bid and basis number on GrainBids. Not
          live, not intraday: the settlement date is on every number.
        </p>
        <div className="mt-5 flex flex-wrap items-center gap-2 text-sm">
          <span className="rounded-full bg-cream/10 px-3 py-1 font-medium">
            {settleDate ? `Settlement date: ${settleDate}` : "Settlement date unavailable"}
          </span>
          <span className="rounded-full bg-cream/10 px-3 py-1">Dollars per bushel</span>
        </div>
      </section>

      {priced.length === 0 ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream p-6 shadow-card">
          <h2 className="text-lg font-semibold">Settlements unavailable right now</h2>
          <p className="mt-2 text-sm leading-6 text-field-900/65">
            The prior-day settlement feed did not return prices, so this page
            shows none rather than guessing. Cash bids and basis are still on
            the board.
          </p>
          <Link
            href="/best-bids"
            className="mt-4 inline-flex rounded-full bg-wheat px-4 py-2 text-sm font-semibold text-field-900 hover:brightness-95"
          >
            Search cash bids
          </Link>
        </section>
      ) : (
        <>
          <section aria-label="Front-month settlements" className="mt-8">
            <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">
              Front month
            </h2>
            <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {priced.map(({ strip, contracts }) => {
                const front = contracts[0];
                return (
                  <div
                    key={strip.commodity ?? front.symbol}
                    className="rounded-card border border-field-900/10 bg-cream p-4 shadow-card"
                  >
                    <p className="text-sm font-semibold">{strip.commodity}</p>
                    <p className="mt-0.5 text-xs text-field-900/55">
                      {front.contract_month} · {strip.exchange}
                    </p>
                    <p className="mt-3 text-2xl font-bold tracking-tight">
                      {formatSettle(front.settle ?? front.price, strip.unit)}
                      <span className="ml-1 text-xs font-medium text-field-900/55">
                        {displayUnit(strip.unit)}
                      </span>
                    </p>
                  </div>
                );
              })}
            </div>
          </section>

          <section aria-label="Settlement strip by commodity" className="mt-10">
            <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">
              Settlement strip
            </h2>
            <div className="mt-3 grid gap-4 md:grid-cols-2">
              {priced.map(({ strip, contracts }) => (
                <div
                  key={strip.commodity}
                  className="overflow-hidden rounded-card border border-field-900/10 bg-cream shadow-card"
                >
                  <div className="flex items-baseline justify-between bg-field-50 px-5 py-3">
                    <h3 className="font-semibold">{strip.commodity}</h3>
                    <span className="text-xs text-field-900/55">
                      {strip.exchange} · {displayUnit(strip.unit)}
                      {strip.currency ? ` ${strip.currency}` : ""}
                    </span>
                  </div>
                  <table className="min-w-full text-left text-sm">
                    <thead>
                      <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                        <th className="px-5 py-2 font-medium">Contract month</th>
                        <th className="px-5 py-2 font-medium">Symbol</th>
                        <th className="px-5 py-2 text-right font-medium">Settlement</th>
                      </tr>
                    </thead>
                    <tbody>
                      {contracts.map((row, idx) => (
                        <tr
                          key={row.symbol ?? idx}
                          className={`border-b border-field-900/5 last:border-0 ${
                            idx === 0 ? "bg-field-50/60 font-semibold" : ""
                          }`}
                        >
                          <td className="px-5 py-2">{row.contract_month ?? "—"}</td>
                          <td className="px-5 py-2 text-field-900/60">{row.symbol ?? "—"}</td>
                          <td className="px-5 py-2 text-right tabular-nums">
                            {formatSettle(row.settle ?? row.price, strip.unit)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>
          </section>
        </>
      )}

      {(unpriced.length > 0 || priced.length > 0) && (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream p-6 shadow-card">
          <h2 className="text-lg font-semibold">Not shown, on purpose</h2>
          <p className="mt-2 text-sm leading-6 text-field-900/65">
            {unpriced.length > 0
              ? `${unpriced.map((s) => s.commodity).join(", ")} and ICE canola have no prior-day settlement in this feed, so they stay blank here — never estimated, never filled with a delayed quote. `
              : "ICE canola has no prior-day settlement in this feed, so it stays blank here — never estimated, never filled with a delayed quote. "}
            Cash price is futures plus basis: a strong basis can beat a higher
            futures month at a farther elevator.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link
              href="/best-bids"
              className="inline-flex rounded-full bg-wheat px-4 py-2 text-sm font-semibold text-field-900 hover:brightness-95"
            >
              Search cash bids
            </Link>
            <Link
              href="/basis"
              className="inline-flex rounded-full border border-field-900/20 bg-cream px-4 py-2 text-sm font-medium hover:border-field-900/40"
            >
              Basis tracker
            </Link>
            <Link
              href="/research/daily"
              className="inline-flex rounded-full border border-field-900/20 bg-cream px-4 py-2 text-sm font-medium hover:border-field-900/40"
            >
              Daily Briefing
            </Link>
          </div>
        </section>
      )}

      <p className="mt-6 text-xs leading-5 text-field-900/50">
        Prior-day end-of-day settlements published in USDA AMS daily grain
        reports{settleDate ? `, settlement date ${settleDate}` : ""}. Settlement
        prices are a reference for cash bids and basis, not a tradable quote.
        Confirm the live market and the bid with your buyer before selling.
      </p>
    </main>
  );
}
