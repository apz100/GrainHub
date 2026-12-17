import Link from "next/link";

import { API_BASE } from "@/lib/api";

/**
 * Production pricing page — the combos/bundles model (plan
 * decision #15, Adam-approved 2026-12-06).
 *
 * Four bundles, prices in CAD. BidsPro starts at the founding
 *   price (Adam, Dec 16): $29.99/mo or $249/yr — BUYABLE NOW
 *   (Pro + Research live), with a 30-day founding trial.
 *   Standard BidsPro trial stays 14 days.
 * Tiles render cheapest → most expensive by annual price.
 * Wording is a draft for Adam's approval (Dec 17 overnight).
 * - Elevator $335/yr or $28/mo — coming soon (in build)
 * - Advisor $2,256/yr or $188/mo — coming soon (in build)
 * - Complete $2,499/yr or $229/mo — coming soon (needs all four live)
 * Alerts $50/mo real-time upgrade, add-on to any bundle.
 *
 * The catalog is fetched live from GET /api/billing/catalog so the
 * page can never drift from the API; the numbers below are the
 * fallback when the API is unreachable (they are the same
 * Adam-approved figures).
 */

type Bundle = {
  key: string;
  name: string;
  silos: string[];
  annual_cents: number;
  monthly_cents: number;
  trial_days: number;
  founding_trial_days: number | null;
  buyable: boolean;
  blocked_reason: string | null;
  tagline: string;
  includes: string[];
};

type Catalog = {
  currency: string;
  bundles: Bundle[];
  alerts_addon: { key: string; name: string; monthly_cents: number; tagline: string };
};

const FALLBACK_CATALOG: Catalog = {
  currency: "CAD",
  bundles: [
    {
      key: "grower",
      name: "BidsPro",
      silos: ["pro", "research"],
      annual_cents: 24900,
      monthly_cents: 2999,
      trial_days: 14,
      founding_trial_days: 30,
      buyable: true,
      blocked_reason: null,
      tagline: "Find the best bid, track basis, and sell with the market in front of you.",
      includes: [
        "Every live cash bid — best bids by radius, basis and price history",
        "Research depth — WASDE, export sales, crop progress, news & analysis",
        "Watchlists, saved searches and the free Daily Briefing",
      ],
    },
    {
      key: "elevator",
      name: "Elevator",
      silos: ["ops", "pro"],
      annual_cents: 33500,
      monthly_cents: 2800,
      trial_days: 14,
      founding_trial_days: null,
      buyable: false,
      blocked_reason: "In build — opens for sale when it is ready. No checkout yet.",
      tagline: "For elevators — contracts to settlements, with the live bid board beside it.",
      includes: [
        "Contracts, scale tickets, settlements and e-signing",
        "Every live cash bid — best bids by radius, basis and price history",
      ],
    },
    {
      key: "advisor",
      name: "Advisor",
      silos: ["advisor", "research", "pro"],
      annual_cents: 225600,
      monthly_cents: 18800,
      trial_days: 0,
      founding_trial_days: null,
      buyable: false,
      blocked_reason: "In build — opens for sale when it is ready. No checkout yet.",
      tagline: "A marketing plan built on your numbers — breakeven, percent sold, storage and cash-flow needs.",
      includes: [
        "Sell / scale-in / hold guidance with a tranche selling plan",
        "Everything in BidsPro",
        "Money-back guarantee instead of a free trial",
      ],
    },
    {
      key: "complete",
      name: "Complete",
      silos: ["pro", "research", "advisor", "ops"],
      annual_cents: 249900,
      monthly_cents: 22900,
      trial_days: 14,
      founding_trial_days: null,
      buyable: false,
      blocked_reason: "In build — opens when Advisor and Elevator are live. No checkout yet.",
      tagline: "Everything GrainBids does, for businesses that market grain and run elevators.",
      includes: ["Everything in BidsPro, Elevator and Advisor", "One subscription, one invoice"],
    },
  ],
  alerts_addon: {
    key: "alerts",
    name: "Alerts",
    monthly_cents: 5000,
    tagline: "Real-time price alerts as an add-on to any bundle.",
  },
};


function dollars(cents: number): string {
  return `$${(cents / 100).toLocaleString("en-CA")}`;
}

async function loadCatalog(): Promise<Catalog> {
  try {
    const res = await fetch(`${API_BASE}/api/billing/catalog`, { cache: "no-store" });
    if (!res.ok) return FALLBACK_CATALOG;
    const data = (await res.json()) as Catalog;
    if (!Array.isArray(data.bundles) || data.bundles.length === 0) return FALLBACK_CATALOG;
    return data;
  } catch {
    return FALLBACK_CATALOG;
  }
}

export default async function PricingPage() {
  const catalog = await loadCatalog();
  const bundles = [...(catalog.bundles.length > 0 ? catalog.bundles : FALLBACK_CATALOG.bundles)].sort(
    (a, b) => a.annual_cents - b.annual_cents,
  );

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-black/50">GrainBids / Pricing</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        One subscription. Pick your level.
      </h1>
      <p className="mt-2 max-w-2xl text-sm text-black/65">
        BidsPro starts at $29.99 CAD / $19.99 USD per month founding. One
        subscription, one invoice. Annual prices in Canadian dollars.
      </p>

      <div className="mt-8 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {bundles.map((bundle) => {
          return (
            <article
              key={bundle.key}
              className={`flex flex-col rounded-lg border p-5 backdrop-blur ${
                bundle.buyable
                  ? "border-black bg-white/80 shadow-sm"
                  : "border-black/10 bg-white/65"
              }`}
            >
              {bundle.buyable ? (
                <p className="mb-2 inline-block w-fit rounded-full bg-black px-2.5 py-1 text-xs font-medium text-white">
                  Available now
                </p>
              ) : (
                <p className="mb-2 inline-block w-fit rounded-full border border-black/20 px-2.5 py-1 text-xs font-medium text-black/60">
                  Coming soon
                </p>
              )}
              <h2 className="text-xl font-semibold">{bundle.name}</h2>
              <p className="mt-1 text-sm text-black/55">{bundle.tagline}</p>
              <p className="mt-3 text-2xl font-semibold">
                {dollars(bundle.annual_cents)} CAD / year
              </p>
              <p className="text-sm text-black/55">
                {bundle.key === "grower"
                  ? "or $29.99 CAD / $19.99 USD / month"
                  : `or ${dollars(bundle.monthly_cents)} CAD / month`}
              </p>
              <ul className="mt-4 flex-1 space-y-2 text-sm text-black/75">
                {bundle.includes.map((feature) => (
                  <li key={feature} className="flex gap-2">
                    <span aria-hidden="true">✓</span>
                    <span>{feature}</span>
                  </li>
                ))}
              </ul>
              {bundle.buyable ? (
                <>
                  <p className="mt-4 text-xs text-black/55">
                    {bundle.founding_trial_days
                      ? `Founding offer — ${bundle.founding_trial_days}-day free trial, no card (standard trial ${bundle.trial_days} days). The trial starts when you check out, not when you sign up.`
                      : bundle.trial_days > 0
                        ? `${bundle.trial_days}-day free trial, no card. The trial starts when you check out, not when you sign up.`
                        : "No free trial — money-back guarantee instead."}
                  </p>
                  <Link
                    href="/signup"
                    className="mt-3 inline-flex justify-center rounded-md bg-black px-3 py-2 text-sm font-medium text-white hover:bg-black/85"
                  >
                    {bundle.founding_trial_days
                      ? `Start your ${bundle.founding_trial_days}-day founding trial`
                      : "Start your free trial"}
                  </Link>
                </>
              ) : (
                <>
                  <p className="mt-4 border-t border-black/10 pt-3 text-xs text-black/55">
                    {bundle.blocked_reason}
                  </p>
                  <span className="mt-3 inline-flex justify-center rounded-md border border-black/20 bg-white/80 px-3 py-2 text-sm font-medium text-black/50">
                    Coming soon — no checkout yet
                  </span>
                </>
              )}
            </article>
          );
        })}
      </div>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Alerts — $50 / month add-on</h2>
        <p className="mt-1 text-sm text-black/65">
          {catalog.alerts_addon?.tagline ?? FALLBACK_CATALOG.alerts_addon.tagline}{" "}
          Added at checkout to any bundle.
        </p>
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">What stays free, forever</h2>
        <p className="mt-1 text-sm text-black/65">
          The best-bid page, market search, research pages, a sample
          newsletter and source health. They are the product&apos;s proof —
          gating them would kill the funnel. No account needed for any of
          them.
        </p>
        <div className="mt-4 flex flex-wrap gap-3">
          <Link href="/best-bids" className="rounded-md border border-black/20 bg-white/80 px-3 py-2 text-sm hover:border-black/40">
            Browse best bids — free
          </Link>
          <Link href="/research" className="rounded-md border border-black/20 bg-white/80 px-3 py-2 text-sm hover:border-black/40">
            Read the research — free
          </Link>
        </div>
        <h3 className="mt-6 text-sm font-semibold">Pricing notes</h3>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-black/65">
          <li>Annual prices are Canadian dollars. BidsPro monthly is $29.99 CAD / $19.99 USD founding.</li>
          <li>Coming-soon bundles open for sale when they are ready — no checkout, no charge until then.</li>
        </ul>
        <p className="mt-3 text-sm text-black/55">
          Billing (Stripe) is being connected — the free trial starts at
          checkout, and the coming-soon bundles open for sale when they
          are ready. BidsPro starts at the $29.99 CAD / $19.99 USD
          monthly founding price. Nothing on this page charges anyone
          anything yet.
        </p>
      </section>
    </main>
  );
}
