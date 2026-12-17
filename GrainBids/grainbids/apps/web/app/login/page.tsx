"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import {
  AuthError,
  AuthShell,
  authInputClass,
  authPrimaryClass,
} from "@/app/_components/auth-shell";
import { ensureOrg, getSession, isAuthConfigured, signInWithEmail } from "@/lib/auth";

/** Sign in — Supabase Auth (email + password), then /account. */
export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (getSession()) router.replace("/account");
  }, [router]);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (!isAuthConfigured()) {
      setError("Sign-in is not set up yet. Check back soon.");
      return;
    }
    setBusy(true);
    try {
      await signInWithEmail(email.trim(), password);
      await ensureOrg();
      router.push("/account");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      eyebrow="GrainBids / Sign in"
      title="Welcome back."
      intro="Sign in for your saved searches, watchlists, alerts, subscription, and billing."
    >
      <p className="text-xs font-bold uppercase tracking-[0.16em] text-field-700">
        Your account
      </p>
      <h2 className="mt-2 font-serif text-3xl tracking-tight text-field-900">Sign in</h2>
      <p className="mt-2 text-sm leading-6 text-ink/60">
        Use the email and password from your GrainBids account.
      </p>

      <form onSubmit={onSubmit} className="mt-7 space-y-5" noValidate>
        <div>
          <label htmlFor="login-email" className="text-sm font-semibold text-field-900">
            Email
          </label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className={authInputClass}
            placeholder="you@example.com"
          />
        </div>
        <div>
          <div className="flex items-center justify-between gap-3">
            <label htmlFor="login-password" className="text-sm font-semibold text-field-900">
              Password
            </label>
            <button
              type="button"
              onClick={() => setShowPassword((value) => !value)}
              className="text-xs font-bold text-field-700 underline-offset-4 hover:underline"
            >
              {showPassword ? "Hide" : "Show"}
            </button>
          </div>
          <input
            id="login-password"
            type={showPassword ? "text" : "password"}
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={authInputClass}
          />
        </div>
        <AuthError message={error} />
        <button type="submit" disabled={busy} className={authPrimaryClass}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>

      <div className="mt-6 rounded-2xl bg-field-50 p-4 text-sm leading-6 text-ink/65 ring-1 ring-field-100">
        No account yet?{" "}
        <Link href="/signup" className="font-bold text-field-700 underline-offset-4 hover:underline">
          Create one — it&apos;s free
        </Link>
        . BidsPro starts with a 30-day founding trial at checkout.
      </div>
    </AuthShell>
  );
}
