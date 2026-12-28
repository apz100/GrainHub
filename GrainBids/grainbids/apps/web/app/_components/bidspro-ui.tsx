import Link from "next/link";
import type { ReactNode } from "react";

/**
 * Shared shell for the BidsPro-gated Watchlists and Alerts pages.
 * Copy note: headings/subcopy are draft wording for Adam's approval;
 * prices are the live BidsPro founding figures from /pricing.
 */

export const inputClass =
  "w-full rounded-xl border border-field-900/15 bg-cream px-3 py-2.5 text-sm text-field-900 outline-none transition focus:border-field-700 focus:ring-2 focus:ring-field-100";
export const labelClass = "mb-1.5 block text-sm font-semibold text-field-900";
export const primaryBtn =
  "inline-flex min-h-[2.75rem] items-center justify-center rounded-full bg-field-800 px-5 py-2.5 text-sm font-bold text-cream transition hover:bg-field-700 disabled:cursor-not-allowed disabled:opacity-50";
export const goldBtn =
  "inline-flex min-h-[2.75rem] items-center justify-center rounded-full bg-wheat px-5 py-2.5 text-sm font-bold text-field-900 transition hover:bg-wheat/80 disabled:cursor-not-allowed disabled:opacity-50";
export const ghostBtn =
  "inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-field-900/15 bg-cream px-4 py-2.5 text-sm font-semibold text-field-900 transition hover:border-field-700 disabled:cursor-not-allowed disabled:opacity-50";

export function BidsProHero({
  eyebrow,
  title,
  body,
  stats,
  children,
}: {
  eyebrow: string;
  title: string;
  body: string;
  stats: { label: string; value: string }[];
  children?: ReactNode;
}) {
  return (
    <section className="overflow-hidden rounded-[2rem] bg-field-900 text-cream shadow-lift">
      <div className="px-5 py-7 sm:px-8 sm:py-9">
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">{eyebrow}</p>
        <h1 className="mt-2 max-w-2xl font-serif text-3xl leading-tight tracking-tight sm:text-4xl">{title}</h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-cream/80 sm:text-base">{body}</p>
        {children}
        <dl className="mt-6 grid grid-cols-3 gap-3">
          {stats.map((stat) => (
            <div key={stat.label} className="rounded-2xl bg-cream/10 px-4 py-3">
              <dd className="text-xl font-bold tabular-nums sm:text-2xl">{stat.value}</dd>
              <dt className="mt-0.5 text-xs font-medium text-cream/70">{stat.label}</dt>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

export function BidsProGate({ feature, includes }: { feature: string; includes: string[] }) {
  return (
    <section className="mt-6 overflow-hidden rounded-card border border-field-900/10 bg-cream shadow-card">
      <div className="grid md:grid-cols-[1.2fr_0.8fr]">
        <div className="p-6 sm:p-8">
          <p className="inline-flex rounded-full bg-field-100 px-3 py-1 text-[11px] font-bold uppercase tracking-[0.16em] text-field-800">
            BidsPro feature
          </p>
          <h2 className="mt-3 font-serif text-2xl tracking-tight text-field-900 sm:text-3xl">
            {feature} is part of BidsPro
          </h2>
          <p className="mt-2 max-w-xl text-sm leading-6 text-field-900/65">
            Searching best bids, the market board, research pages and the Daily
            Briefing stay free. Saving searches and getting alerted when your
            price hits needs BidsPro.
          </p>
          <ul className="mt-5 grid gap-2.5 text-sm text-field-900 sm:grid-cols-2">
            {includes.map((item) => (
              <li key={item} className="flex gap-2">
                <span aria-hidden className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-field-100 text-[11px] font-bold text-field-800">✓</span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href="/pricing" className={goldBtn}>See BidsPro pricing</Link>
            <Link href="/login" className={ghostBtn}>Sign in</Link>
            <Link href="/best-bids" className="inline-flex min-h-[2.75rem] items-center px-2 text-sm font-semibold text-field-700 hover:underline">
              Search best bids free →
            </Link>
          </div>
        </div>
        <aside className="bg-field-50 p-6 sm:p-8">
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-field-700">BidsPro founding price</p>
          <p className="mt-3 text-3xl font-bold tabular-nums text-field-900">
            $29.99 <span className="text-base font-semibold">CAD</span>
            <span className="text-field-900/40"> / </span>
            $19.99 <span className="text-base font-semibold">USD</span>
          </p>
          <p className="mt-1 text-sm text-field-900/60">per month, or $249.99 CAD/year</p>
          <div className="mt-5 space-y-2 border-t border-field-900/10 pt-5 text-sm text-field-900/65">
            <p><span className="font-semibold text-field-900">Free:</span> best-bid search, market board, research, Daily Briefing, price alerts.</p>
            <p><span className="font-semibold text-field-900">BidsPro:</span> watchlists, saved searches and research depth.</p>
          </div>
        </aside>
      </div>
    </section>
  );
}

export function SectionCard({
  eyebrow,
  title,
  body,
  action,
  children,
}: {
  eyebrow: string;
  title: string;
  body?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="mt-6 rounded-card border border-field-900/10 bg-cream p-5 shadow-card sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-field-700">{eyebrow}</p>
          <h2 className="mt-1 font-serif text-2xl tracking-tight text-field-900">{title}</h2>
          {body ? <p className="mt-1.5 max-w-2xl text-sm leading-6 text-field-900/60">{body}</p> : null}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

export function StatusPill({ active, label }: { active: boolean; label?: string }) {
  return (
    <span className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-bold uppercase tracking-wide ${active ? "bg-field-100 text-field-800" : "bg-field-900/5 text-field-900/50"}`}>
      {label ?? (active ? "Active" : "Paused")}
    </span>
  );
}

export type { BidPreviewRow } from "./bidspro-helpers";
import type { BidPreviewRow } from "./bidspro-helpers";

export { companyTown, signedBasis } from "./bidspro-helpers";
import { companyTown, signedBasis } from "./bidspro-helpers";

export function BidRows({
  rows,
  emptyMessage,
  targetCash,
  targetBasis,
}: {
  rows: BidPreviewRow[];
  emptyMessage: string;
  targetCash?: number | null;
  targetBasis?: number | null;
}) {
  const sorted = [...rows].sort((a, b) => (b.cash_price_bu ?? -Infinity) - (a.cash_price_bu ?? -Infinity));
  if (sorted.length === 0) {
    return <p className="mt-5 rounded-2xl bg-field-50 px-4 py-5 text-sm text-field-900/60">{emptyMessage}</p>;
  }
  return (
    <ol className="mt-5 divide-y divide-field-900/5 overflow-hidden rounded-2xl border border-field-900/10">
      {sorted.map((row, index) => {
        const hit =
          (targetCash != null && row.cash_price_bu != null && row.cash_price_bu >= targetCash) ||
          (targetBasis != null && row.basis != null && row.basis >= targetBasis);
        return (
          <li key={row.id} className={`flex items-center gap-3 px-4 py-3.5 sm:px-5 ${index === 0 ? "bg-field-50" : "bg-cream"}`}>
            <span aria-hidden className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-bold tabular-nums ${index === 0 ? "bg-wheat text-field-900" : "bg-field-50 text-field-700"}`}>
              {index + 1}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold text-field-900">
                {companyTown(row)}
                {hit ? <span className="ml-2 rounded-full bg-field-800 px-2 py-0.5 align-middle text-[10px] font-bold uppercase tracking-wide text-wheat">Target hit</span> : null}
              </p>
              <p className="mt-0.5 truncate text-xs text-field-900/55">
                {[row.commodity_name, row.delivery_label ? `${row.delivery_label} delivery` : null, row.futures_month ? `Futures: ${row.futures_month}` : null]
                  .filter(Boolean)
                  .join(" · ") || "—"}
              </p>
            </div>
            <div className="shrink-0 text-right">
              <p className="text-lg font-bold tabular-nums leading-tight text-field-900">
                {row.cash_price_bu == null ? "—" : `$${row.cash_price_bu.toFixed(2)}/bu${row.currency ? ` ${row.currency}` : ""}`}
              </p>
              <p className={`mt-0.5 text-sm font-semibold tabular-nums ${row.basis != null && row.basis >= 0 ? "text-field-700" : "text-field-900/55"}`}>
                {signedBasis(row.basis)}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
