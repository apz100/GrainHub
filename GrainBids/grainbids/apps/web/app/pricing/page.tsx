import Link from "next/link";

import { API_BASE } from "@/lib/api";
import PricingPlans from "./pricing-plans";

/**
 * Production pricing page — the combos/bundles model (plan
 * decision #15, Adam-approved 2026-12-06).
 *
 * Four bundles, prices in CAD. BidsPro starts at the founding
 *   price (Adam, Dec 16): $29.99/mo or $249.99/yr — BUYABLE NOW
 *   (Pro + Research live), with a 30-day founding trial.
 *   Standard BidsPro trial stays 14 days.
 * Tiles render cheapest → most expensive by annual price.
 * Wording is a draft for Adam's approval (Dec 17 overnight).
 * - Elevator $799.99/yr or $79.99/mo — coming soon (in build)
 * - Advisor $1,499.99/yr or $149.99/mo — coming soon (in build)
 * - Complete $1,999.99/yr or $199.99/mo — coming soon (needs all four live)
 * Alerts $49.99/mo real-time upgrade, add-on to any bundle.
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
      annual_cents: 24999,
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
      annual_cents: 79999,
      monthly_cents: 7999,
      trial_days: 14,
      founding_trial_days: null,
      buyable: false,
      blocked_reason: "In build — opens for sale when it is ready. No checkout yet.",
      tagline: "For elevators — contracts to settlements, with the live bid board beside it.",
      includes: [
        "Contracts, scale tickets, delivery progress and grower portal",
        "E-signing and settlement payments are not included yet",
        "Every live cash bid — best bids by radius, basis and price history",
      ],
    },
    {
      key: "advisor",
      name: "Advisor",
      silos: ["advisor", "research", "pro"],
      annual_cents: 149999,
      monthly_cents: 14999,
      trial_days: 0,
      founding_trial_days: null,
      buyable: false,
      blocked_reason: "In build — opens for sale when it is ready. No checkout yet.",
      tagline: "A marketing plan built on your numbers — breakeven, percent sold, storage and cash-flow needs.",
      includes: [
        "Sell / scale-in / hold guidance with a tranche selling plan",
        "Everything in BidsPro",
        "Rules-based plan from your numbers and live bids — not a forecast",
      ],
    },
    {
      key: "complete",
      name: "Complete",
      silos: ["pro", "research", "advisor", "ops"],
      annual_cents: 199999,
      monthly_cents: 19999,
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
    monthly_cents: 4999,
    tagline: "Real-time price alerts as an add-on to any bundle.",
  },
};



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

      <PricingPlans bundles={bundles} />

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Alerts add-on — $49.99 CAD / month</h2>
        <p className="mt-1 text-sm text-black/65">
          {catalog.alerts_addon?.tagline ?? FALLBACK_CATALOG.alerts_addon.tagline}{" "}
          Monthly only — no annual Alerts price is offered. Added at checkout to any bundle.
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
