import Link from "next/link";
import { SHOW_FUTURES } from "@/lib/features";

export const metadata = {
  title: "About GrainBids",
  description:
    "GrainBids compares cash grain bids from public boards across Canada and the U.S., with GrainTracker flows, free daily reports, and USDA research in plain language.",
};

const PRINCIPLES = [
  {
    title: "Independent of every elevator",
    body: "GrainBids does not buy grain, broker sales, or take commissions. No buyer pays to rank higher — bids are sorted by the price and distance you choose.",
  },
  {
    title: "Real company bids only",
    body: "Homepage and best-bid prices are standing bids from named companies at named delivery points, shown Company – Town. Regional averages are labelled as averages, never dressed up as bids.",
  },
  {
    title: "Source and date on every number",
    body: "Every price carries where it came from and when it was captured. If a board is stale or a source is down, the page says so instead of quietly showing old numbers as live.",
  },
  {
    title: "Currencies never blended",
    body: "Canadian bids stay in CAD and U.S. bids stay in USD, labelled on every row. Raw bids are never converted or averaged across the border.",
  },
];

const STEPS = [
  {
    title: "Search by radius",
    body: "Enter a town, postal code, or ZIP, set your haul radius, and pick your grains. Bids come back grouped by delivery month, ranked by cash price and basis.",
    href: "/best-bids",
    cta: "Search best bids",
  },
  {
    title: "Read the market behind the bid",
    body: "Basis movers, regional averages, vessel and rail flows, and terminal stocks show whether local demand is pulling grain — or backing away.",
    href: "/more-than-bids",
    cta: "See more than bids",
  },
  {
    title: "Get the Daily Briefing free",
    body: SHOW_FUTURES
      ? "A plain-language read on cash prices, basis, settlements, and the latest USDA releases, every weekday morning. No card, no trial clock."
      : "A plain-language read on cash prices, basis, and the latest USDA releases, every weekday morning. No card, no trial clock.",
    href: "/research/daily",
    cta: "Read today's briefing",
  },
];

const FAQS = [
  {
    q: "Where do the cash bids come from?",
    a: "Public buyer boards — elevator, co-op, processor, and terminal price pages across Canada and the U.S. — plus public USDA AMS state and regional reports for the labelled average layers. GrainBids does not use prices from private emails or login-only portals.",
  },
  {
    q: "Why is a buyer near me missing?",
    a: "Some buyers only publish prices inside a customer portal, and some regions — parts of the Prairies and Quebec especially — have no public per-elevator boards at all. Where that is the case, GrainBids shows the labelled regional or provincial average instead of inventing a bid. Coverage grows as new public boards are found; the source-health page shows every source being tracked.",
  },
  ...(SHOW_FUTURES ? [{
    q: "Are the futures prices live?",
    a: "No. Futures references are prior-day settlements from USDA AMS, labelled with their trade date. Cash price and basis are the numbers that decide what you get paid, so those lead every page.",
  }] : []),
  {
    q: "Is this marketing advice?",
    a: "No. GrainBids is market information: prices, flows, stocks, and research in plain language. What you sell, when, and to whom stays your call — confirm any bid with the buyer before hauling.",
  },
];

export default function AboutPage() {
  return (
    <main className="mx-auto w-full max-w-7xl px-4 pb-16 sm:px-6">
      <section
        aria-labelledby="about-heading"
        className="mt-6 rounded-[2rem] bg-field-900 px-5 py-10 text-cream shadow-card sm:mt-10 sm:px-10 sm:py-14"
      >
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-wheat">
          About GrainBids
        </p>
        <h1
          id="about-heading"
          className="mt-3 max-w-3xl font-serif text-3xl tracking-tight sm:text-5xl"
        >
          Built in Ontario, independent of every elevator.
        </h1>
        <p className="mt-4 max-w-2xl text-sm leading-6 text-cream/80 sm:text-base sm:leading-7">
          Comparing bids used to mean checking buyer websites one by one and
          reading USDA reports written for analysts. GrainBids puts cash bids
          from public boards across Canada and the U.S. in one place — with
          the flows, stocks, and research behind the price — so one search
          answers &ldquo;who is paying what near me, and why?&rdquo;
        </p>
        <ul className="mt-6 flex flex-wrap gap-2 text-xs font-semibold">
          {["Canada + U.S. in one place", "Cash price + basis on every bid", "Free daily report"].map(
            (chip) => (
              <li
                key={chip}
                className="rounded-full border border-cream/25 bg-cream/10 px-3 py-1.5"
              >
                {chip}
              </li>
            ),
          )}
        </ul>
        <div className="mt-7 flex flex-col gap-3 sm:flex-row">
          <Link href="/best-bids" className="gb-btn-primary">
            Compare best bids
          </Link>
          <Link
            href="/research/daily"
            className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-cream/40 px-6 py-3 text-sm font-semibold text-cream transition hover:bg-cream/10"
          >
            Get the free daily report
          </Link>
        </div>
      </section>

      <section aria-labelledby="principles-heading" className="mt-10 sm:mt-12">
        <p className="gb-eyebrow">How we work</p>
        <h2
          id="principles-heading"
          className="mt-2 font-serif text-2xl tracking-tight sm:text-4xl"
        >
          Four rules every page follows.
        </h2>
        <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {PRINCIPLES.map((item, index) => (
            <article key={item.title} className="gb-card flex h-full flex-col p-5">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-field-900 text-sm font-bold text-wheat">
                {index + 1}
              </span>
              <h3 className="mt-3 text-base font-semibold text-field-900">{item.title}</h3>
              <p className="mt-1.5 flex-1 text-sm leading-6 text-ink/65">{item.body}</p>
            </article>
          ))}
        </div>
      </section>

      <section aria-labelledby="steps-heading" className="mt-10 sm:mt-12">
        <p className="gb-eyebrow">Start here</p>
        <h2
          id="steps-heading"
          className="mt-2 font-serif text-2xl tracking-tight sm:text-4xl"
        >
          Three ways in, all free.
        </h2>
        <div className="mt-6 grid gap-3 md:grid-cols-3">
          {STEPS.map((step) => (
            <Link key={step.title} href={step.href} className="gb-card-link flex h-full flex-col p-5">
              <h3 className="text-base font-semibold text-field-900">{step.title}</h3>
              <p className="mt-1.5 flex-1 text-sm leading-6 text-ink/65">{step.body}</p>
              <span className="mt-4 text-sm font-semibold text-field-700">{step.cta} →</span>
            </Link>
          ))}
        </div>
      </section>

      <section
        aria-labelledby="free-heading"
        className="mt-10 rounded-[2rem] border border-field-900/10 bg-cream px-5 py-8 shadow-card sm:mt-12 sm:px-8 sm:py-10"
      >
        <div className="grid gap-8 lg:grid-cols-2">
          <div>
            <p className="gb-eyebrow">Free forever</p>
            <h2
              id="free-heading"
              className="mt-2 font-serif text-2xl tracking-tight sm:text-3xl"
            >
              The numbers are free. The watching is BidsPro.
            </h2>
            <p className="mt-3 text-sm leading-6 text-ink/70 sm:text-base">
              Cash bids, basis, GrainTracker flows, the Daily Briefing, and the
              USDA research pages are free to read — raw numbers should not sit
              behind a paywall. Price alerts are free. BidsPro adds the saved searches and watchlists
              that watch the board for you, at $29.99 CAD /
              $19.99 USD a month founding, or $249.99 CAD a year.
            </p>
            <div className="mt-5 flex flex-col gap-3 sm:flex-row">
              <Link href="/pricing" className="gb-btn-primary">
                See pricing
              </Link>
              <Link href="/source-health" className="gb-btn-secondary">
                See every source we track
              </Link>
            </div>
          </div>
          <ul className="grid content-start gap-3 text-sm leading-6">
            {[
              "Free: best-bid search, companies, basis, regional averages",
              "Free: vessel, rail, and CGC terminal stocks (GrainTracker)",
              "Free: Daily Briefing and USDA dataset pages",
              "Free: price alerts",
              "BidsPro: saved searches and watchlists",
            ].map((line) => (
              <li key={line} className="gb-check rounded-card bg-field-50 px-4 py-3">
                <span aria-hidden="true" className="font-bold text-field-700">
                  ✓
                </span>
                <span>{line}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section aria-labelledby="faq-heading" className="mt-10 sm:mt-12">
        <p className="gb-eyebrow">Questions</p>
        <h2 id="faq-heading" className="mt-2 font-serif text-2xl tracking-tight sm:text-4xl">
          Straight answers.
        </h2>
        <div className="mt-6 grid gap-3 lg:grid-cols-2">
          {FAQS.map((faq) => (
            <details key={faq.q} className="gb-faq">
              <summary>{faq.q}</summary>
              <p className="px-5 pb-5 text-sm leading-6 text-ink/70">{faq.a}</p>
            </details>
          ))}
        </div>
      </section>
    </main>
  );
}
