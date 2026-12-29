"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import {
  AuthError,
  AuthShell,
  authPrimaryClass,
  authSecondaryClass,
} from "@/app/_components/auth-shell";
import { API_BASE } from "@/lib/api";
import {
  fetchWithAuth,
  getSession,
  signOut,
  type AccountSummary,
} from "@/lib/auth";
import { BIDSPRO, bundleDisplayName, siloDisplayName } from "@/lib/bidspro";
import DashboardSections from "./dashboard-sections";

type SubscriptionSummary = {
  org_id: string;
  status: string;
  bundle: string | null;
  silos: string[];
  alerts_addon: boolean;
  trial_ends_at: string | null;
  current_period_end: string | null;
  stripe_configured: boolean;
};

const QUICK_LINKS = [
  { href: "/companies", title: "Bids Search", body: "Every bid by company, town, or grain." },
  { href: "/best-bids", title: "Best bids", body: "Best prices within your haul radius." },
  { href: "/bids", title: "Grain Markets", body: "Best regional prices, best bids, basis." },
  { href: "/advisor", title: "Advisor", body: "Your incremental selling plan." },
  { href: "/alerts", title: "Price alerts", body: "Know when a bid reaches your target." },
  { href: "/research/daily", title: "Daily Briefing", body: "The market report before you start the day." },
] as const;

/**
 * Account page — signed-in org, subscription, and billing.
 * BidsPro is the buyable bundle. Checkout keeps the founding
 * 30-day trial; other bundles stay coming soon with no checkout.
 */
export default function AccountPage() {
  const router = useRouter();
  const [account, setAccount] = useState<AccountSummary | null>(null);
  const [subscription, setSubscription] = useState<SubscriptionSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [interval, setInterval] = useState<"annual" | "monthly">("annual");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    async function load() {
      if (!getSession()) {
        setLoading(false);
        return;
      }
      try {
        const [meRes, subRes] = await Promise.all([
          fetchWithAuth(`${API_BASE}/api/auth/me`),
          fetchWithAuth(`${API_BASE}/api/billing/subscription`),
        ]);
        if (!meRes.ok) {
          const data = (await meRes.json().catch(() => ({}))) as Record<string, unknown>;
          throw new Error(
            typeof data.detail === "string"
              ? data.detail
              : `Could not load your account (${meRes.status})`,
          );
        }
        setAccount((await meRes.json()) as AccountSummary);
        if (subRes.ok) setSubscription((await subRes.json()) as SubscriptionSummary);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  async function startCheckout() {
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const res = await fetchWithAuth(`${API_BASE}/api/billing/checkout`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        // Founding offer: launch checkouts use the 30-day trial.
        // When Adam ends the founding offer, flip founding to false.
        body: JSON.stringify({ bundle: "grower", interval, founding: true }),
      });
      const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      if (!res.ok) {
        throw new Error(
          typeof data.detail === "string" ? data.detail : `Checkout failed (${res.status})`,
        );
      }
      if (typeof data.url === "string" && data.url) {
        window.location.href = data.url;
        return;
      }
      throw new Error("Checkout did not return a URL — try again.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function openPortal() {
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const res = await fetchWithAuth(`${API_BASE}/api/billing/portal`, { method: "POST" });
      const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      if (!res.ok) {
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : `Billing portal failed (${res.status})`,
        );
      }
      if (typeof data.url === "string" && data.url) {
        window.location.href = data.url;
        return;
      }
      throw new Error("The billing portal did not return a URL — try again.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function onSignOut() {
    await signOut();
    router.push("/");
  }

  if (loading) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 sm:py-10" aria-busy="true">
        <div className="animate-pulse overflow-hidden rounded-[2rem] bg-cream shadow-lift ring-1 ring-field-900/10 lg:grid lg:grid-cols-2">
          <div className="min-h-72 bg-field-900/90 p-8">
            <div className="h-3 w-28 rounded-full bg-cream/25" />
            <div className="mt-5 h-10 w-3/4 rounded-xl bg-cream/20" />
            <div className="mt-3 h-4 w-2/3 rounded-full bg-cream/15" />
          </div>
          <div className="space-y-4 p-8">
            <div className="h-8 w-1/2 rounded-xl bg-field-100" />
            <div className="h-24 rounded-card bg-field-50" />
            <div className="h-24 rounded-card bg-field-50" />
          </div>
        </div>
        <p className="sr-only">Loading your account…</p>
      </main>
    );
  }

  if (!getSession() || !account) {
    return (
      <AuthShell
        eyebrow="GrainBids / Account"
        title="Your market, saved."
        intro="Sign in for saved searches, watchlists, alerts, subscription, and billing."
      >
        <p className="text-xs font-bold uppercase tracking-[0.16em] text-field-700">
          Account
        </p>
        <h2 className="mt-2 font-serif text-3xl tracking-tight text-field-900">
          Sign in to continue
        </h2>
        <p className="mt-3 text-[15px] leading-7 text-ink/65">
          {error || "Your free account keeps your searches and alerts in one place."}
        </p>
        <div className="mt-7 grid gap-3 sm:grid-cols-2">
          <Link href="/login" className={authPrimaryClass}>
            Sign in
          </Link>
          <Link href="/signup" className={authSecondaryClass}>
            Create free account
          </Link>
        </div>
        <p className="mt-5 text-sm leading-6 text-ink/55">
          Just browsing?{" "}
          <Link href="/best-bids" className="font-bold text-field-700 underline-offset-4 hover:underline">
            Search best bids free
          </Link>
          .
        </p>
      </AuthShell>
    );
  }

  const sub = subscription ?? account.subscription;
  const status = sub.status;
  const isPaying = status === "trialing" || status === "active";
  const trialEnds = sub.trial_ends_at
    ? new Date(sub.trial_ends_at).toLocaleDateString("en-CA", {
        year: "numeric",
        month: "long",
        day: "numeric",
      })
    : null;
  const periodEnds = sub.current_period_end
    ? new Date(sub.current_period_end).toLocaleDateString("en-CA", {
        year: "numeric",
        month: "long",
        day: "numeric",
      })
    : null;

  return (
    <main className="mx-auto w-full max-w-6xl overflow-x-clip px-4 py-6 sm:px-6 sm:py-10">
      <section className="relative overflow-hidden rounded-[2rem] bg-field-900 p-6 text-cream shadow-lift sm:p-9">
        <div
          aria-hidden="true"
          className="absolute -right-20 -top-24 h-64 w-64 rounded-full bg-field-700/50 blur-3xl"
        />
        <div className="relative flex flex-wrap items-end justify-between gap-6">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">
              GrainBids / Account
            </p>
            <h1 className="mt-3 font-serif text-4xl leading-tight tracking-tight sm:text-5xl">
              Your dashboard
            </h1>
            <p className="mt-3 text-[15px] text-cream/75">
              Signed in as <strong className="text-cream">{account.email ?? "—"}</strong>
            </p>
          </div>
          <div className="rounded-card bg-cream/10 px-5 py-4 ring-1 ring-cream/15">
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-wheat">Plan</p>
            <p className="mt-1 font-serif text-3xl tracking-tight">
              {isPaying ? bundleDisplayName(sub.bundle) : "Free"}
            </p>
            <p className="mt-1 text-sm capitalize text-cream/70">
              {status === "trialing" ? "Founding trial" : status}
            </p>
          </div>
        </div>
      </section>

      <DashboardSections />

      <div className="mt-5 grid gap-5 lg:grid-cols-[1.08fr_0.92fr]">
        <section className="rounded-card bg-cream p-6 shadow-card ring-1 ring-field-900/10 sm:p-7">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-field-700">
                Subscription
              </p>
              <h2 className="mt-2 font-serif text-3xl tracking-tight text-field-900">
                {isPaying ? bundleDisplayName(sub.bundle) : BIDSPRO.name}
              </h2>
            </div>
            <span className="rounded-full bg-field-100 px-3 py-1 text-xs font-bold text-field-800">
              {isPaying
                ? status === "trialing"
                  ? "Trial active"
                  : "Active"
                : `${BIDSPRO.foundingTrialDays}-day founding trial`}
            </span>
          </div>

          {isPaying ? (
            <>
              <p className="mt-4 text-[15px] leading-7 text-ink/65">
                {status === "trialing" ? "Your free trial is running." : "Your subscription is active."}
                {trialEnds ? ` Trial ends ${trialEnds}.` : ""}
                {periodEnds ? ` Current period ends ${periodEnds}.` : ""}
              </p>
              <ul className="mt-5 space-y-2.5 text-sm leading-6 text-ink/75">
                {(sub.silos.length > 0 ? sub.silos : ["pro", "research"]).map((silo) => (
                  <li key={silo} className="flex gap-2.5">
                    <span aria-hidden="true" className="font-black text-field-700">✓</span>
                    <span>{siloDisplayName(silo)}</span>
                  </li>
                ))}
                {sub.alerts_addon ? (
                  <li className="flex gap-2.5">
                    <span aria-hidden="true" className="font-black text-field-700">✓</span>
                    <span>Real-time Alerts add-on</span>
                  </li>
                ) : null}
              </ul>
              <button
                onClick={openPortal}
                disabled={busy}
                className={`${authSecondaryClass} mt-6 disabled:opacity-55`}
              >
                {busy ? "Opening billing…" : "Manage billing"}
              </button>
            </>
          ) : (
            <>
              <p className="mt-4 text-[15px] leading-7 text-ink/65">
                You are on the free plan. BidsPro adds the full bid search, saved
                searches, watchlists, alerts, basis history, and research analysis.
              </p>
              <ul className="mt-5 grid gap-2.5 text-sm leading-6 text-ink/75 sm:grid-cols-2">
                {BIDSPRO.benefits.map((benefit) => (
                  <li key={benefit} className="flex gap-2.5">
                    <span aria-hidden="true" className="font-black text-field-700">✓</span>
                    <span>{benefit}</span>
                  </li>
                ))}
              </ul>

              <div
                className="mt-6 grid grid-cols-2 gap-2 rounded-2xl bg-field-50 p-2 ring-1 ring-field-100"
                role="group"
                aria-label="BidsPro billing interval"
              >
                <button
                  type="button"
                  aria-pressed={interval === "annual"}
                  onClick={() => setInterval("annual")}
                  className={`rounded-xl px-4 py-3 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-field-700 ${
                    interval === "annual"
                      ? "bg-field-900 text-cream shadow-sm"
                      : "text-field-900 hover:bg-cream"
                  }`}
                >
                  <span className="block text-xs font-bold uppercase tracking-[0.14em] opacity-70">
                    Annual
                  </span>
                  <span className="mt-1 block font-bold">{BIDSPRO.annualCad} / year</span>
                </button>
                <button
                  type="button"
                  aria-pressed={interval === "monthly"}
                  onClick={() => setInterval("monthly")}
                  className={`rounded-xl px-4 py-3 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-field-700 ${
                    interval === "monthly"
                      ? "bg-field-900 text-cream shadow-sm"
                      : "text-field-900 hover:bg-cream"
                  }`}
                >
                  <span className="block text-xs font-bold uppercase tracking-[0.14em] opacity-70">
                    Monthly founding
                  </span>
                  <span className="mt-1 block font-bold">
                    {BIDSPRO.monthlyCad} / {BIDSPRO.monthlyUsd}
                  </span>
                </button>
              </div>

              <button
                onClick={startCheckout}
                disabled={busy}
                className={`${authPrimaryClass} mt-5`}
              >
                {busy
                  ? "Opening checkout…"
                  : `Start ${BIDSPRO.foundingTrialDays}-day founding trial`}
              </button>
              <p className="mt-3 text-center text-xs leading-5 text-ink/50">
                Trial starts at checkout.{" "}
                <Link href="/pricing" className="font-bold text-field-700 underline-offset-4 hover:underline">
                  Compare all plans
                </Link>
              </p>
              {!subscription?.stripe_configured ? (
                <p className="mt-4 rounded-xl bg-field-50 px-4 py-3 text-sm leading-6 text-ink/60 ring-1 ring-field-100">
                  Billing is being connected — checkout opens once it lands. Your free
                  account is ready now.
                </p>
              ) : null}
            </>
          )}

          <div className="mt-5 space-y-3">
            <AuthError message={error} />
            {notice ? (
              <p role="status" className="rounded-xl bg-field-50 px-4 py-3 text-sm text-ink/65 ring-1 ring-field-100">
                {notice}
              </p>
            ) : null}
          </div>
        </section>

        <div className="space-y-5">
          <section className="rounded-card bg-cream p-6 shadow-card ring-1 ring-field-900/10 sm:p-7">
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-field-700">
              Jump back in
            </p>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
              {QUICK_LINKS.map((link) => (
                <Link
                  key={link.href}
                  href={link.href}
                  className="group rounded-2xl bg-field-50 p-4 ring-1 ring-field-100 transition hover:bg-field-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-field-700"
                >
                  <span className="flex items-center justify-between gap-3 font-bold text-field-900">
                    {link.title}
                    <span aria-hidden="true" className="transition-transform group-hover:translate-x-0.5">→</span>
                  </span>
                  <span className="mt-1.5 block text-sm leading-6 text-ink/60">{link.body}</span>
                </Link>
              ))}
            </div>
          </section>

          <section className="rounded-card bg-cream p-6 shadow-card ring-1 ring-field-900/10 sm:p-7">
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-field-700">
              Account details
            </p>
            <dl className="mt-4 space-y-3 text-sm">
              <div className="flex flex-wrap justify-between gap-2 border-b border-field-900/10 pb-3">
                <dt className="text-ink/55">Email</dt>
                <dd className="font-semibold text-field-900">{account.email ?? "—"}</dd>
              </div>
              <div className="flex flex-wrap justify-between gap-2 border-b border-field-900/10 pb-3">
                <dt className="text-ink/55">Plan</dt>
                <dd className="font-semibold text-field-900">
                  {isPaying ? bundleDisplayName(sub.bundle) : "Free"}
                </dd>
              </div>
              <div className="flex flex-wrap justify-between gap-2">
                <dt className="text-ink/55">Status</dt>
                <dd className="font-semibold capitalize text-field-900">{status}</dd>
              </div>
            </dl>
            <button onClick={onSignOut} className={`${authSecondaryClass} mt-6 w-full sm:w-auto`}>
              Sign out
            </button>
          </section>
        </div>
      </div>
    </main>
  );
}
