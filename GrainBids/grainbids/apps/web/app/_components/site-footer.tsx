import Link from "next/link";

import { SHOW_FUTURES } from "@/lib/features";
import Wordmark from "./wordmark";

const COLUMNS: Array<{ title: string; links: Array<{ href: string; label: string }> }> = [
  {
    title: "Prices",
    links: [
      { href: "/best-bids", label: "Best bids" },
      { href: "/bids", label: "Grain Markets" },
      { href: "/regional-prices", label: "Regional prices" },
      { href: "/companies", label: "Companies" },
      ...(SHOW_FUTURES ? [{ href: "/futures", label: "Futures" }] : []),
      { href: "/basis", label: "Basis" },
    ],
  },
  {
    title: "GrainTracker",
    links: [
      { href: "/research/vessel-flows", label: "Vessel flows" },
      { href: "/research/rail-flows", label: "Rail flows" },
      { href: "/research/cgc-stocks", label: "CGC grain stocks" },
    ],
  },
  {
    title: "Research",
    links: [
      { href: "/research/daily", label: "Daily market report" },
      { href: "/research/articles", label: "Articles" },
      { href: "/research", label: "USDA research" },
      { href: "/research/analysis", label: "Daily analysis" },
      { href: "/calendar", label: "Report calendar" },
    ],
  },
  {
    title: "GrainBids",
    links: [
      { href: "/about", label: "About GrainBids" },
      { href: "/more-than-bids", label: "More than bids" },
      { href: "/pricing", label: "Pricing" },
      { href: "/newsletter", label: "Newsletter" },
      { href: "/signup", label: "Create account" },
      { href: "/login", label: "Sign in" },
      { href: "/source-health", label: "Source health" },
    ],
  },
];

export default function SiteFooter() {
  return (
    <footer className="mt-16 border-t border-field-900/15 bg-field-900 text-cream">
      <div className="mx-auto grid w-full max-w-7xl grid-cols-2 gap-x-4 gap-y-10 px-4 py-12 sm:px-6 md:grid-cols-[1.4fr_repeat(4,1fr)] md:gap-10">
        <div className="col-span-2 min-w-0 md:col-span-1">
          <Wordmark className="text-3xl" />
          <p className="mt-3 max-w-sm text-sm leading-6 text-cream/70">
            North American cash bids{SHOW_FUTURES ? ", futures," : ""} and USDA research for farmers and
            merchandisers — with the source and date on every number.
          </p>
        </div>
        {COLUMNS.map((col) => (
          <nav key={col.title} aria-label={col.title}>
            <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-wheat">
              {col.title}
            </h2>
            <ul className="mt-4 space-y-1 text-sm">
              {col.links.map((link) => (
                <li key={link.href}>
                  <Link
                    href={link.href}
                    className="inline-flex min-h-[2.75rem] items-center py-1 text-cream/80 transition hover:text-cream md:min-h-[2.25rem]"
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        ))}
      </div>
      <div className="border-t border-cream/10">
        <div className="mx-auto flex w-full max-w-7xl flex-wrap gap-x-6 gap-y-2 px-4 py-5 text-xs text-cream/55 sm:px-6">
          <span>Market information only — not marketing advice.</span>
          <span>Prices are delayed and carry their capture time; confirm before trading.</span>
          <span>GrainBids is independent and not affiliated with any elevator company.</span>
        </div>
      </div>
    </footer>
  );
}
