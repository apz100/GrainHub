import Link from "next/link";
import type { ReactNode } from "react";

import { BIDSPRO } from "@/lib/bidspro";

export const authInputClass =
  "mt-1.5 w-full rounded-xl border border-field-900/15 bg-white px-3.5 py-3 text-[15px] text-ink shadow-sm outline-none transition placeholder:text-ink/35 focus:border-field-700 focus:ring-4 focus:ring-field-100";
export const authPrimaryClass =
  "inline-flex w-full items-center justify-center rounded-full bg-wheat px-5 py-3 text-sm font-bold text-field-900 shadow-sm transition hover:bg-[#ffd83d] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-field-700 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-55";
export const authSecondaryClass =
  "inline-flex items-center justify-center rounded-full border border-field-900/15 bg-white px-5 py-3 text-sm font-semibold text-field-900 transition hover:border-field-700 hover:bg-field-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-field-700 focus-visible:ring-offset-2";

export function AuthShell({
  eyebrow,
  title,
  intro,
  children,
}: {
  eyebrow: string;
  title: string;
  intro: string;
  children: ReactNode;
}) {
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 sm:py-10">
      <div className="grid overflow-hidden rounded-[2rem] border-t-4 border-t-wheat bg-field-100 shadow-lift ring-1 ring-field-900/10 lg:grid-cols-[0.92fr_1.08fr]">
        <section className="relative order-2 overflow-hidden bg-field-900 p-6 text-cream sm:p-9 lg:order-1 lg:p-11">
          <div
            aria-hidden="true"
            className="absolute -right-24 -top-24 h-64 w-64 rounded-full bg-field-700/50 blur-3xl"
          />
          <div className="relative">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">
              {eyebrow}
            </p>
            <h1 className="mt-3 max-w-md font-serif text-4xl leading-[1.05] tracking-tight sm:text-5xl">
              {title}
            </h1>
            <p className="mt-4 max-w-md text-[15px] leading-7 text-cream/75">{intro}</p>

            <div className="mt-6 rounded-card bg-white/10 p-4 ring-1 ring-white/15 backdrop-blur">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">
                    Founding offer
                  </p>
                  <h2 className="mt-1 font-serif text-2xl tracking-tight">{BIDSPRO.name}</h2>
                </div>
                <span className="rounded-full bg-wheat px-3 py-1 text-xs font-bold text-field-900">
                  {BIDSPRO.foundingTrialDays}-day trial
                </span>
              </div>
              <p className="mt-3 text-xl font-bold tracking-tight">
                {BIDSPRO.monthlyCad}
                <span className="text-sm font-semibold text-cream/65"> / month</span>
              </p>
              <p className="mt-1 text-sm text-cream/70">
                or {BIDSPRO.monthlyUsd} / month · {BIDSPRO.annualCad} / year
              </p>
              <ul className="mt-4 space-y-2 text-sm leading-6 text-cream/85">
                {BIDSPRO.benefits.map((benefit) => (
                  <li key={benefit} className="flex gap-2.5">
                    <span
                      aria-hidden="true"
                      className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-wheat text-[11px] font-bold text-field-900"
                    >
                      ✓
                    </span>
                    <span>{benefit}</span>
                  </li>
                ))}
              </ul>
              <Link
                href="/pricing"
                className="mt-5 inline-flex text-sm font-bold text-wheat underline-offset-4 hover:underline"
              >
                Compare plans →
              </Link>
            </div>

            <p className="mt-5 text-xs leading-5 text-cream/55">
              Free account first. The founding trial starts at checkout, not at sign-up.
            </p>
          </div>
        </section>

        <section className="order-1 bg-field-100 p-6 sm:p-9 lg:order-2 lg:p-11">{children}</section>
      </div>
    </main>
  );
}

export function AuthError({ message }: { message: string }) {
  if (!message) return null;
  return (
    <p
      role="alert"
      className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm leading-6 text-red-800"
    >
      {message}
    </p>
  );
}
