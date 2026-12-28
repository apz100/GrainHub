"use client";

import Link from "next/link";
import { useState } from "react";

export type Bundle = {
  key: string; name: string; silos: string[];
  annual_cents: number; monthly_cents: number;
  trial_days: number; founding_trial_days: number | null;
  buyable: boolean; blocked_reason: string | null;
  tagline: string; includes: string[];
};

const fmt = (cents: number) =>
  `$${(cents / 100).toLocaleString("en-CA", { minimumFractionDigits: cents % 100 ? 2 : 0, maximumFractionDigits: 2 })}`;

export default function PricingPlans({ bundles }: { bundles: Bundle[] }) {
  const [annual, setAnnual] = useState(true);
  const sorted = [...bundles].sort((a, b) => a.annual_cents - b.annual_cents);
  return (
    <>
      <div className="mt-6 inline-flex rounded-full border border-field-900/15 bg-field-100 p-1" role="group" aria-label="Billing period">
        {(["Monthly", "Annual"] as const).map((label) => {
          const active = annual === (label === "Annual");
          return (
            <button key={label} type="button" aria-pressed={active}
              onClick={() => setAnnual(label === "Annual")}
              className={`rounded-full px-4 py-1.5 text-sm font-medium ${active ? "bg-field-900 text-wheat" : "text-field-800/70 hover:text-field-900"}`}>
              {label}
            </button>
          );
        })}
      </div>
      <div className="mt-4 grid gap-4 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        <article className="flex flex-col rounded-card border border-field-200 border-t-4 border-t-wheat bg-field-50 p-5 text-field-900 shadow-card">
          <p className="mb-2 inline-block w-fit rounded-full bg-wheat px-2.5 py-1 text-xs font-bold text-field-900">
            Free
          </p>
          <h2 className="text-xl font-semibold">Free</h2>
          <p className="mt-1 text-sm text-field-800/75">Search every bid and watch your local market.</p>
          <p className="mt-3 text-2xl font-semibold">$0</p>
          <p className="text-sm text-field-800/75">No card needed</p>
          <ul className="mt-4 flex-1 space-y-2 text-sm text-field-900/85">
            {[
              "Search every bid by company, town or commodity",
              "Today's top bids",
              "Best bids near you by haul radius",
              "Target price alerts",
              "Saved locations and watchlist",
            ].map((f) => (
              <li key={f} className="flex gap-2"><span aria-hidden="true" className="font-bold text-brass">✓</span><span>{f}</span></li>
            ))}
          </ul>
          <Link href="/signup" className="mt-3 inline-flex justify-center rounded-full bg-wheat px-3 py-2 text-sm font-bold text-field-900 hover:bg-field-100">
            Create free account
          </Link>
        </article>
        {sorted.map((b) => {
          const saveCents = b.monthly_cents * 12 - b.annual_cents;
          const savePct = Math.round((saveCents / (b.monthly_cents * 12)) * 100);
          return (
            <article key={b.key} className={`flex flex-col rounded-card border p-5 text-field-900 ${b.buyable ? "border-field-700 border-t-4 border-t-wheat bg-field-100 shadow-card" : "border-field-900/15 border-t-4 border-t-field-200 bg-field-50"}`}>
              <p className={`mb-2 inline-block w-fit rounded-full px-2.5 py-1 text-xs font-medium ${b.buyable ? "bg-field-800 text-wheat" : "border border-field-900/25 bg-field-100 text-field-800/75"}`}>
                {b.buyable ? "Available now" : "Coming soon"}
              </p>
              <h2 className="text-xl font-semibold">{b.name}</h2>
              <p className="mt-1 text-sm text-field-800/75">{b.tagline}</p>
              <p className="mt-3 text-2xl font-semibold">
                {annual ? `${fmt(b.annual_cents)} CAD / year` : b.key === "grower" ? "$29.99 CAD / month" : `${fmt(b.monthly_cents)} CAD / month`}
              </p>
              <p className="text-sm text-field-800/75">
                {annual
                  ? `or ${b.key === "grower" ? "$29.99 CAD / $19.99 USD" : `${fmt(b.monthly_cents)} CAD`} / month`
                  : `or ${fmt(b.annual_cents)} CAD / year`}
              </p>
              <p className="mt-1 text-xs text-field-800/65">
                Annual = {fmt(Math.round(b.annual_cents / 12))}/mo
                {saveCents > 0 ? ` · saves ${fmt(saveCents)} (${savePct}%) vs monthly` : " · same as 12 monthly payments"}
              </p>
              <ul className="mt-4 flex-1 space-y-2 text-sm text-field-900/85">
                {b.includes.map((f) => (
                  <li key={f} className="flex gap-2"><span aria-hidden="true" className="font-bold text-brass">✓</span><span>{f}</span></li>
                ))}
              </ul>
              {b.buyable ? (
                <>
                  <p className="mt-4 text-xs text-field-800/75">
                    {b.founding_trial_days
                      ? `Founding offer — ${b.founding_trial_days}-day free trial, no card (standard trial ${b.trial_days} days). The trial starts when you check out, not when you sign up.`
                      : b.trial_days > 0 ? `${b.trial_days}-day free trial, no card. The trial starts when you check out, not when you sign up.`
                      : "No free trial — money-back guarantee instead."}
                  </p>
                  <Link href="/signup" className="mt-3 inline-flex justify-center rounded-full bg-field-900 px-3 py-2 text-sm font-bold text-wheat hover:bg-field-800">
                    {b.founding_trial_days ? `Start your ${b.founding_trial_days}-day founding trial` : "Start your free trial"}
                  </Link>
                </>
              ) : (
                <>
                  <p className="mt-4 border-t border-field-900/15 pt-3 text-xs text-field-800/75">{b.blocked_reason}</p>
                  <span className="mt-3 inline-flex justify-center rounded-md border border-field-900/20 bg-field-100 px-3 py-2 text-sm font-medium text-field-800/65">Coming soon — no checkout yet</span>
                </>
              )}
            </article>
          );
        })}
      </div>
    </>
  );
}
