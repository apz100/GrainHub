import Link from "next/link";

import { isAdminRole, USER_ROLE } from "@/lib/api";
import HeaderAccount from "./header-account";
import Wordmark from "./wordmark";

type NavItem = { href: string; label: string };

const PRIMARY_NAV: NavItem[] = [
  { href: "/companies", label: "Search" },
  { href: "/best-bids", label: "Best Bids" },
  { href: "/bids", label: "Market" },
  { href: "/futures", label: "Futures" },
  { href: "/#graintracker", label: "GrainTracker" },
  { href: "/research", label: "Research" },
  { href: "/pricing", label: "Pricing" },
];

const MORE_NAV: NavItem[] = [
  { href: "/today", label: "Today" },
  { href: "/regional-prices", label: "Regional Prices" },
  { href: "/companies", label: "Companies" },
  { href: "/basis", label: "Basis" },
  { href: "/history", label: "History" },
  { href: "/research/analysis", label: "Daily Analysis" },
  { href: "/research/articles", label: "Articles" },
  { href: "/calendar", label: "Calendar" },
  { href: "/newsletter", label: "Newsletter" },
  { href: "/source-health", label: "Source Health" },
  { href: "/advisor", label: "Advisor" },
  { href: "/elevator", label: "Elevator" },
  { href: "/alerts", label: "Alerts" },
  { href: "/quotes", label: "Quotes" },
  { href: "/watchlists", label: "Watchlists" },
  { href: "/account", label: "Account" },
];

// Internal-only: never in the public menu. Prototypes are design mockups,
// not production pages, so they sit behind the admin role with Sources/Settings.
const ADMIN_NAV: NavItem[] = [
  { href: "/sources", label: "Sources" },
  { href: "/settings", label: "Settings" },
  { href: "/prototypes", label: "Prototypes" },
];

export default function TopNav() {
  const admin = isAdminRole(USER_ROLE);
  const extra = admin ? [...MORE_NAV, ...ADMIN_NAV] : MORE_NAV;
  return (
    <header className="sticky top-0 z-40 border-b border-field-900/20 bg-gradient-to-r from-[#123524] via-[#1d5c33] to-[#2e7d46] text-cream shadow-card">
      <div className="mx-auto flex h-16 w-full max-w-7xl items-center gap-2 px-3 sm:gap-3 sm:px-6">
        <Link href="/" className="flex shrink-0 items-center" aria-label="GrainBids home">
          <Wordmark className="text-[1.35rem] sm:text-[1.7rem]" />
        </Link>

        <nav aria-label="Primary" className="ml-auto hidden items-center gap-0.5 whitespace-nowrap text-sm xl:flex">
          {PRIMARY_NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="rounded-full px-3 py-2 font-medium text-cream/85 transition hover:bg-cream/10 hover:text-cream"
            >
              {item.label}
            </Link>
          ))}
          <details className="nav-menu relative">
            <summary className="rounded-full px-3 py-2 font-medium text-cream/85 transition hover:bg-cream/10 hover:text-cream">
              More
            </summary>
            <div className="absolute right-0 top-full mt-2 grid w-56 gap-0.5 rounded-card border border-field-900/10 bg-cream p-2 shadow-lift">
              {extra.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className="rounded-lg px-3 py-2 text-sm text-ink/80 transition hover:bg-field-50 hover:text-field-900"
                >
                  {item.label}
                </Link>
              ))}
            </div>
          </details>
        </nav>

        <div className="ml-auto flex shrink-0 items-center gap-1.5 sm:gap-2 xl:ml-3">
          <Link
            href="/companies"
            aria-label="Search bids"
            className="inline-flex min-h-[2.5rem] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full bg-wheat px-3 py-2 text-sm font-bold text-field-900 transition hover:bg-wheat/80 sm:px-4 xl:hidden"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
              <circle cx="11" cy="11" r="7" />
              <path d="m20 20-3.5-3.5" />
            </svg>
            <span className="sm:hidden">Bids</span>
            <span className="hidden sm:inline">Search bids</span>
          </Link>
          <HeaderAccount />
          <Link
            href="/#market-report"
            className="hidden min-h-[2.5rem] shrink-0 items-center whitespace-nowrap rounded-full border border-cream/40 bg-cream/10 px-4 py-2 text-sm font-semibold text-cream transition hover:bg-cream/20 2xl:inline-flex"
          >
            Free daily report
          </Link>
        </div>
        <details className="nav-menu shrink-0 xl:hidden">
          <summary
            aria-label="Open menu"
            className="inline-flex min-h-[2.75rem] items-center gap-1.5 rounded-full border border-cream/40 bg-cream/10 px-3 py-2 text-sm font-semibold text-cream sm:px-3.5"
          >
            Menu
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
              <path d="M4 7h16M4 12h16M4 17h16" />
            </svg>
          </summary>
          <nav
            aria-label="Site"
            className="absolute inset-x-3 top-[4.25rem] grid max-h-[calc(100dvh-5.5rem)] gap-0.5 overflow-y-auto rounded-card border border-field-900/10 bg-cream p-2 shadow-lift"
          >
            {[...PRIMARY_NAV, ...extra].map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className="flex min-h-[2.75rem] items-center rounded-lg px-3 py-2 text-[0.95rem] font-medium text-ink/85 transition hover:bg-field-50"
              >
                {item.label}
              </Link>
            ))}
            <Link
              href="/#market-report"
              className="mt-1 flex min-h-[2.75rem] items-center justify-center rounded-full bg-wheat px-4 py-2.5 font-bold text-field-900"
            >
              Free daily report
            </Link>
          </nav>
        </details>
      </div>
    </header>
  );
}
