import Link from "next/link";

import { isAdminRole, USER_ROLE } from "@/lib/api";

type NavItem = { href: string; label: string };

const PRIMARY_NAV: NavItem[] = [
  { href: "/best-bids", label: "Best Bids" },
  { href: "/bids", label: "Market" },
  { href: "/futures", label: "Futures" },
  { href: "/research/daily", label: "Daily Report" },
  { href: "/research", label: "Research" },
  { href: "/pricing", label: "Pricing" },
];

const MORE_NAV: NavItem[] = [
  { href: "/today", label: "Today" },
  { href: "/regional-prices", label: "Regional Prices" },
  { href: "/basis", label: "Basis" },
  { href: "/history", label: "History" },
  { href: "/research/analysis", label: "Daily Analysis" },
  { href: "/research/articles", label: "Articles" },
  { href: "/calendar", label: "Calendar" },
  { href: "/newsletter", label: "Newsletter" },
  { href: "/source-health", label: "Source Health" },
  { href: "/alerts", label: "Alerts" },
  { href: "/quotes", label: "Quotes" },
  { href: "/watchlists", label: "Watchlists" },
  { href: "/account", label: "Account" },
  { href: "/prototypes", label: "Prototypes" },
];

const ADMIN_NAV: NavItem[] = [
  { href: "/sources", label: "Sources" },
  { href: "/settings", label: "Settings" },
];

function WheatMark() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className="h-7 w-7 shrink-0 text-wheat"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M12 22V9" />
      <path d="M12 9C12 6 10 3.5 6.5 3c.3 3.5 2.3 5.7 5.5 6Z" />
      <path d="M12 9c0-3 2-5.5 5.5-6-.3 3.5-2.3 5.7-5.5 6Z" />
      <path d="M12 14c0-2.6-1.8-4.8-4.8-5.2.3 3 2 4.9 4.8 5.2Z" />
      <path d="M12 14c0-2.6 1.8-4.8 4.8-5.2-.3 3-2 4.9-4.8 5.2Z" />
    </svg>
  );
}

export default function TopNav() {
  const admin = isAdminRole(USER_ROLE);
  const extra = admin ? [...MORE_NAV, ...ADMIN_NAV] : MORE_NAV;
  return (
    <header className="sticky top-0 z-40 border-b border-field-900/20 bg-gradient-to-r from-[#123524] via-[#1d5c33] to-[#2e7d46] text-white shadow-card">
      <div className="mx-auto flex h-16 w-full max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2" aria-label="GrainBids home">
          <WheatMark />
          <span className="font-serif text-[1.7rem] leading-none tracking-tight text-white">
            GrainBids
          </span>
        </Link>

        <nav aria-label="Primary" className="hidden items-center gap-1 text-sm lg:flex">
          {PRIMARY_NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="rounded-full px-3.5 py-2 font-medium text-white/85 transition hover:bg-white/10 hover:text-white"
            >
              {item.label}
            </Link>
          ))}
          <details className="nav-menu relative">
            <summary className="rounded-full px-3.5 py-2 font-medium text-white/85 transition hover:bg-white/10 hover:text-white">
              More
            </summary>
            <div className="absolute right-0 top-full mt-2 grid w-56 gap-0.5 rounded-card border border-black/10 bg-cream p-2 shadow-lift">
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
          <Link
            href="/#market-report"
            className="ml-2 inline-flex min-h-[2.5rem] items-center rounded-full bg-wheat px-4 py-2 font-bold text-field-900 transition hover:bg-[#ffd83d]"
          >
            Free daily report
          </Link>
        </nav>

        <details className="nav-menu lg:hidden">
          <summary
            aria-label="Open menu"
            className="inline-flex min-h-[2.75rem] items-center gap-2 rounded-full border border-white/40 bg-white/10 px-4 py-2 text-sm font-semibold text-white"
          >
            Menu
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
              <path d="M4 7h16M4 12h16M4 17h16" />
            </svg>
          </summary>
          <nav
            aria-label="Site"
            className="absolute inset-x-3 top-[4.25rem] grid max-h-[calc(100dvh-5.5rem)] gap-0.5 overflow-y-auto rounded-card border border-black/10 bg-cream p-2 shadow-lift"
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
