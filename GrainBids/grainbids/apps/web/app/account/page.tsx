"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { API_BASE } from "@/lib/api";
import {
  fetchWithAuth,
  getSession,
  signOut,
  type AccountSummary,
} from "@/lib/auth";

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

const SILO_LABELS: Record<string, string> = {
  pro: "Price Finder Pro",
  research: "Research Pro",
  advisor: "Advisor",
  ops: "Elevator Ops",
};

/**
 * Account page — the signed-in account's org, subscription and
 * billing. BidsPro is the one buyable bundle: annual/monthly toggle
 * + a 14-day trial checkout. Advisor / Elevator / Complete are
 * coming soon (no checkout button). The customer portal opens
 * once a Stripe customer exists.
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
          throw new Error(typeof data.detail === "string" ? data.detail : `Could not load your account (${meRes.status})`);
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
        // Founding offer (Adam, Dec 6 23:06): launch checkouts use
        // the 30-day founding trial. When the founding offer ends
        // (Adam's call — first N buyers or a date), this flips to
        // founding: false and the standard 14-day trial applies.
        body: JSON.stringify({ bundle: "grower", interval, founding: true }),
      });
      const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      if (!res.ok) {
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : `Checkout failed (${res.status})`,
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
          typeof data.detail === "string" ? data.detail : `Billing portal failed (${res.status})`,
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
      <main className="mx-auto w-full max-w-2xl px-4 py-8 sm:px-6 sm:py-12">
        <p className="text-sm text-black/55">Loading your account…</p>
      </main>
    );
  }

  if (!getSession() || !account) {
    return (
      <main className="mx-auto w-full max-w-2xl px-4 py-8 sm:px-6 sm:py-12">
        <p className="text-xs uppercase tracking-[0.16em] text-black/50">GrainBids / Account</p>
        <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight">Your account</h1>
        <p className="mt-2 text-sm text-black/65">
          {error || "Sign in to see your subscription and billing."}
        </p>
        <div className="mt-4 flex flex-wrap gap-3">
          <Link href="/login" className="rounded-md bg-black px-3 py-2 text-sm font-medium text-white hover:bg-black/85">
            Sign in
          </Link>
          <Link href="/signup" className="rounded-md border border-black/20 bg-white/80 px-3 py-2 text-sm hover:border-black/40">
            Create a free account
          </Link>
        </div>
      </main>
    );
  }

  const sub = subscription ?? account.subscription;
  const status = sub.status;
  const isPaying = status === "trialing" || status === "active";
  const trialEnds = sub.trial_ends_at ? new Date(sub.trial_ends_at).toLocaleDateString("en-CA") : null;
  const periodEnds = sub.current_period_end ? new Date(sub.current_period_end).toLocaleDateString("en-CA") : null;

  return (
    <main className="mx-auto w-full max-w-2xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-black/50">GrainBids / Account</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight">Your account</h1>

      <section className="mt-6 rounded-lg border border-black/10 bg-white/80 p-5">
        <p className="text-sm text-black/65">Signed in as</p>
        <p className="font-medium">{account.email ?? "—"}</p>
        <p className="mt-2 text-xs text-black/50">Organisation: {account.org_id}</p>
        <button onClick={onSignOut} className="mt-3 rounded-md border border-black/20 bg-white/80 px-3 py-2 text-sm hover:border-black/40">
          Sign out
        </button>
      </section>

      <section className="mt-4 rounded-lg border border-black/10 bg-white/80 p-5">
        <h2 className="text-lg font-semibold">Subscription</h2>
        {isPaying ? (
          <>
            <p className="mt-1 text-sm">
              <strong>{sub.bundle ? sub.bundle[0].toUpperCase() + sub.bundle.slice(1) : "Paid"}</strong>
              {" — "}
              {status === "trialing" ? "free trial" : "active"}
              {trialEnds ? `, trial ends ${trialEnds}` : ""}
              {periodEnds ? `, renews ${periodEnds}` : ""}
            </p>
            <p className="mt-1 text-sm text-black/65">
              Includes: {sub.silos.length > 0 ? sub.silos.map((s) => SILO_LABELS[s] ?? s).join(", ") : "—"}
              {sub.alerts_addon ? " + real-time Alerts" : ""}
            </p>
            <button
              onClick={openPortal}
              disabled={busy}
              className="mt-4 rounded-md border border-black/20 bg-white/80 px-3 py-2 text-sm hover:border-black/40 disabled:opacity-50"
            >
              Manage billing
            </button>
          </>
        ) : (
          <>
            <p className="mt-1 text-sm text-black/65">
              You are on the free plan — best bids, market search, research
              pages and a sample newsletter. No bundle yet.
            </p>
            <div className="mt-4 border-t border-black/10 pt-4">
              <p className="text-sm font-medium">BidsPro — Price Finder Pro + Research Pro</p>
              <div className="mt-2 flex gap-2">
                <button
                  onClick={() => setInterval("annual")}
                  className={`rounded-md px-3 py-1.5 text-sm ${interval === "annual" ? "bg-black text-white" : "border border-black/20 bg-white/80"}`}
                >
                  $359.88 / year
                </button>
                <button
                  onClick={() => setInterval("monthly")}
                  className={`rounded-md px-3 py-1.5 text-sm ${interval === "monthly" ? "bg-black text-white" : "border border-black/20 bg-white/80"}`}
                >
                  $29.99 / month founding
                </button>
              </div>
              <p className="mt-2 text-xs text-black/55">
                Founding offer: 30-day free trial, no card (standard trial
                14 days). The trial starts when you check out.
              </p>
              <button
                onClick={startCheckout}
                disabled={busy}
                className="mt-3 rounded-md bg-black px-3 py-2 text-sm font-medium text-white hover:bg-black/85 disabled:opacity-50"
              >
                {busy ? "Opening checkout…" : "Start 30-day founding trial"}
              </button>
              <p className="mt-3 text-xs text-black/55">
                Advisor, Elevator and Complete are coming soon — they open for
                sale when their silos go live.{" "}
                <Link href="/pricing" className="underline hover:text-black">
                  See all bundles
                </Link>
              </p>
            </div>
          </>
        )}
        {error ? <p className="mt-3 text-sm text-red-700">{error}</p> : null}
        {notice ? <p className="mt-3 text-sm text-black/65">{notice}</p> : null}
        {!subscription?.stripe_configured && !isPaying ? (
          <p className="mt-3 text-xs text-black/50">
            Billing (Stripe) is being connected — checkout opens once it lands.
            Your free account is ready now.
          </p>
        ) : null}
      </section>
    </main>
  );
}
