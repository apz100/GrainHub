import Link from "next/link";

import { API_BASE } from "@/lib/api";

/**
 * Production pricing page — the combos/bundles model (plan
 * decision #15, Adam-approved 2026-12-06).
 *
 * Four bundles, prices in CAD. BidsPro starts at the founding
 *   price (Adam, Dec 16): $29.99/mo or $359.88/yr — BUYABLE NOW
 *   (Pro + Research live), with a 30-day founding trial.
 *   Standard BidsPro trial stays 14 days. Other bundles are 20%
 *   off the separate annual total.
 * - Advisor $2,256/yr or $188/mo — coming soon (Advisor answers nothing yet)
 * - Elevator $335/yr or $28/mo — coming soon (Ops signing not wired)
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
      annual_cents: 35988,
      monthly_cents: 2999,
      trial_days: 14,
      founding_trial_days: 30,
      buyable: true,
      blocked_reason: null,
      tagline: "Price Finder Pro + Research Pro — everything a grower needs to sell well.",
      includes: [
        "Price Finder Pro — every live cash bid, best bids, price history",
        "Research Pro — WASDE, export sales, crop progress, news & analysis",
        "Daily market report & newsletter",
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
      blocked_reason: "The Advisor answers no questions yet — the LLM provider is still being chosen.",
      tagline: "Advisor + Research Pro + Price Finder Pro — marketing advice on top of the data.",
      includes: [
        "Advisor — ask a question, get a marketing answer",
        "Everything in BidsPro",
        "Money-back guarantee (no free trial until it answers)",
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
      blocked_reason: "Elevator Ops signing is not wired yet — the eSign provider is still being chosen.",
      tagline: "Elevator Ops + Price Finder Pro — run the elevator, watch the market.",
      includes: [
        "Elevator Ops — contracts, scale tickets, settlements, eSign",
        "Price Finder Pro — every live cash bid, best bids, price history",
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
      blocked_reason: "Complete includes Advisor and Elevator Ops, which are not live yet.",
      tagline: "All four silos — the whole platform.",
      includes: ["Everything in BidsPro, Advisor, and Elevator", "One subscription, one invoice"],
    },
  ],
  alerts_addon: {
    key: "alerts",
    name: "Alerts",
    monthly_cents: 5000,
    tagline: "Real-time price alerts as an add-on to any bundle.",
  },
};

// Separate annual prices of the silos in each bundle, for the
// bundle math. These are the plan's anchors (decision #15).
const SEPARATE_ANNUAL: Record<string, number> = {
  grower: 1320, // Pro $120 + Research $1,200
  advisor: 2820, // Advisor $1,500 + Research $1,200 + Pro $120
  elevator: 419, // Ops $299 + Pro $120
  complete: 3119, // Pro $120 + Research $1,200 + Advisor $1,500 + Ops $299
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
  const bundles = catalog.bundles.length > 0 ? catalog.bundles : FALLBACK_CATALOG.bundles;

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">GrainBids / Pricing</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight text-field-900 sm:text-4xl">
        Buy a bundle, not a silo
      </h1>
      <p className="mt-2 max-w-2xl text-sm text-black/65">
        BidsPro starts at $29.99/month founding. One
        subscription, one invoice. Prices in Canadian dollars.
      </p>

      <div className="mt-8 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {bundles.map((bundle) => {
          const separate = SEPARATE_ANNUAL[bundle.key] ?? 0;
          const annual = bundle.annual_cents / 100;
          const saves = separate > 0 ? separate - annual : 0;
          const dark = bundle.buyable;
          return (
            <article
              key={bundle.key}
              className={`relative flex flex-col overflow-hidden rounded-[1.75rem] border p-6 ${
                dark
                  ? "border-field-900 bg-gradient-to-br from-field-900 via-field-800 to-field-700 text-cream shadow-lift"
                  : "border-field-800/15 bg-gradient-to-br from-field-50 via-white to-[#f7ead0] text-ink shadow-card"
              }`}
            >
              {bundle.buyable ? (
                <p className="mb-3 inline-block w-fit rounded-full bg-wheat px-3 py-1 text-xs font-bold text-field-900">
                  Founding price — available now
                </p>
              ) : (
                <p className="mb-3 inline-block w-fit rounded-full border border-field-800/20 bg-white/70 px-3 py-1 text-xs font-semibold text-field-800">
                  Coming soon
                </p>
              )}
              <h2 className="font-serif text-2xl font-semibold tracking-tight">{bundle.name}</h2>
              <p className={`mt-1 text-sm ${dark ? "text-cream/70" : "text-black/55"}`}>{bundle.tagline}</p>
              {bundle.key === "grower" ? (
                <>
                  <p className="mt-4 font-serif text-3xl font-semibold text-wheat">
                    {dollars(bundle.monthly_cents)} / month
                  </p>
                  <p className="text-sm text-cream/70">
                    founding price · or {dollars(bundle.annual_cents)} / year
                  </p>
                </>
              ) : (
                <>
                  <p className="mt-4 font-serif text-3xl font-semibold text-field-900">{dollars(bundle.annual_cents)} / year</p>
                  <p className="text-sm text-black/55">
                    or {dollars(bundle.monthly_cents)} / month
                    {saves > 0 ? ` · saves $${saves.toLocaleString("en-CA")} a year` : ""}
                  </p>
                </>
              )}
              <ul className={`mt-5 flex-1 space-y-2.5 border-t pt-4 text-sm ${dark ? "border-cream/15 text-cream/85" : "border-field-800/10 text-black/75"}`}>
                {bundle.includes.map((feature) => (
                  <li key={feature} className="flex gap-2">
                    <span aria-hidden="true" className={dark ? "font-bold text-wheat" : "font-bold text-field-700"}>✓</span>
                    <span>{feature}</span>
                  </li>
                ))}
              </ul>
              {bundle.buyable ? (
                <>
                  <p className={`mt-4 text-xs ${dark ? "text-cream/65" : "text-black/55"}`}>
                    {bundle.founding_trial_days
                      ? `Founding offer — ${bundle.founding_trial_days}-day free trial, no card (standard trial ${bundle.trial_days} days). The trial starts when you check out, not when you sign up.`
                      : bundle.trial_days > 0
                        ? `${bundle.trial_days}-day free trial, no card. The trial starts when you check out, not when you sign up.`
                        : "No free trial — money-back guarantee instead."}
                  </p>
                  <Link
                    href="/signup"
                    className="gb-btn-brass mt-4 w-full"
                  >
                    {bundle.founding_trial_days
                      ? `Start your ${bundle.founding_trial_days}-day founding trial`
                      : "Start your free trial"}
                  </Link>
                </>
              ) : (
                <>
                  <p className="mt-4 border-t border-field-800/10 pt-3 text-xs text-black/55">
                    {bundle.blocked_reason}
                  </p>
                  <span className="mt-4 inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-field-800/20 bg-white/70 px-4 py-2 text-sm font-semibold text-field-800/60">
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
        <h3 className="mt-6 text-sm font-semibold">How the bundle math works</h3>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-black/65">
          <li>BidsPro — founding price $29.99/month or $359.88/year.</li>
          <li>Advisor — Advisor $1,500/yr + Research $1,200/yr + Pro $120/yr = $2,820, bundle $2,256 (saves $564).</li>
          <li>Elevator — Ops $299/yr + Pro $120/yr = $419, bundle $335 (saves $84).</li>
          <li>Complete — all four silos $3,119/yr, bundle $2,499 (saves $620).</li>
        </ul>
        <p className="mt-3 text-sm text-black/55">
          Billing (Stripe) is being connected — the free trial starts at
          checkout, and the coming-soon bundles open for sale when their
          silos go live. BidsPro starts at the $29.99/month founding
          price. Nothing on this page charges anyone anything yet.
        </p>
      </section>
    </main>
  );
}
