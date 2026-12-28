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
      <div className="mt-6 inline-flex rounded-full border border-field-900/15 bg-cream/80 p-1" role="group" aria-label="Billing period">
        {(["Monthly", "Annual"] as const).map((label) => {
          const active = annual === (label === "Annual");
          return (
            <button key={label} type="button" aria-pressed={active}
              onClick={() => setAnnual(label === "Annual")}
              className={`rounded-full px-4 py-1.5 text-sm font-medium ${active ? "bg-field-900 text-cream" : "text-field-900/60 hover:text-field-900"}`}>
              {label}
            </button>
          );
        })}
      </div>
      <div className="mt-4 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {sorted.map((b) => {
          const saveCents = b.monthly_cents * 12 - b.annual_cents;
          const savePct = Math.round((saveCents / (b.monthly_cents * 12)) * 100);
          return (
            <article key={b.key} className={`flex flex-col rounded-lg border p-5 backdrop-blur ${b.buyable ? "border-field-900 bg-cream/80 shadow-sm" : "border-field-900/10 bg-cream/65"}`}>
              <p className={`mb-2 inline-block w-fit rounded-full px-2.5 py-1 text-xs font-medium ${b.buyable ? "bg-field-900 text-cream" : "border border-field-900/20 text-field-900/60"}`}>
                {b.buyable ? "Available now" : "Coming soon"}
              </p>
              <h2 className="text-xl font-semibold">{b.name}</h2>
              <p className="mt-1 text-sm text-field-900/55">{b.tagline}</p>
              <p className="mt-3 text-2xl font-semibold">
                {annual ? `${fmt(b.annual_cents)} CAD / year` : b.key === "grower" ? "$29.99 CAD / month" : `${fmt(b.monthly_cents)} CAD / month`}
              </p>
              <p className="text-sm text-field-900/55">
                {annual
                  ? `or ${b.key === "grower" ? "$29.99 CAD / $19.99 USD" : `${fmt(b.monthly_cents)} CAD`} / month`
                  : `or ${fmt(b.annual_cents)} CAD / year`}
              </p>
              <p className="mt-1 text-xs text-field-900/50">
                Annual = {fmt(Math.round(b.annual_cents / 12))}/mo
                {saveCents > 0 ? ` · saves ${fmt(saveCents)} (${savePct}%) vs monthly` : " · same as 12 monthly payments"}
              </p>
              <ul className="mt-4 flex-1 space-y-2 text-sm text-field-900/75">
                {b.includes.map((f) => (
                  <li key={f} className="flex gap-2"><span aria-hidden="true">✓</span><span>{f}</span></li>
                ))}
              </ul>
              {b.buyable ? (
                <>
                  <p className="mt-4 text-xs text-field-900/55">
                    {b.founding_trial_days
                      ? `Founding offer — ${b.founding_trial_days}-day free trial, no card (standard trial ${b.trial_days} days). The trial starts when you check out, not when you sign up.`
                      : b.trial_days > 0 ? `${b.trial_days}-day free trial, no card. The trial starts when you check out, not when you sign up.`
                      : "No free trial — money-back guarantee instead."}
                  </p>
                  <Link href="/signup" className="mt-3 inline-flex justify-center rounded-md bg-field-900 px-3 py-2 text-sm font-medium text-cream hover:bg-field-900/85">
                    {b.founding_trial_days ? `Start your ${b.founding_trial_days}-day founding trial` : "Start your free trial"}
                  </Link>
                </>
              ) : (
                <>
                  <p className="mt-4 border-t border-field-900/10 pt-3 text-xs text-field-900/55">{b.blocked_reason}</p>
                  <span className="mt-3 inline-flex justify-center rounded-md border border-field-900/20 bg-cream/80 px-3 py-2 text-sm font-medium text-field-900/50">Coming soon — no checkout yet</span>
                </>
              )}
            </article>
          );
        })}
      </div>
    </>
  );
}
