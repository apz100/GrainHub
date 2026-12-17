"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ensureOrg, getSession, isAuthConfigured, signUpWithEmail } from "@/lib/auth";

/**
 * Sign up — creates a Supabase Auth account (email + password)
 * and provisions the API org for it (one account = one org).
 * The account itself is free; the BidsPro bundle trial starts at
 * checkout on /account, not here.
 */
export default function SignupPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [needsConfirmation, setNeedsConfirmation] = useState(false);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setNeedsConfirmation(false);
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    if (!isAuthConfigured()) {
      setError("Sign-up is not set up yet — Supabase Auth is not configured. Check back soon.");
      return;
    }
    setBusy(true);
    try {
      const { session, needsConfirmation: confirmNeeded } = await signUpWithEmail(email.trim(), password);
      if (confirmNeeded || !session) {
        setNeedsConfirmation(true);
        return;
      }
      await ensureOrg();
      router.push("/account");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (typeof window !== "undefined" && getSession() && !needsConfirmation) {
    // Already signed in — the account page is the next step.
    router.push("/account");
  }

  return (
    <main className="mx-auto w-full max-w-md px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-black/50">GrainBids / Sign up</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight">
        Create your free account
      </h1>
      <p className="mt-2 text-sm text-black/65">
        One account, one organisation. The account is free — the BidsPro
        bundle&apos;s 14-day trial starts when you check out, not when you
        sign up.
      </p>

      {needsConfirmation ? (
        <div className="mt-6 rounded-lg border border-black/15 bg-white/80 p-5">
          <h2 className="text-lg font-semibold">Check your inbox</h2>
          <p className="mt-2 text-sm text-black/65">
            We sent a confirmation link to <strong>{email}</strong>. Click it,
            then sign in — your account will be ready.
          </p>
          <Link href="/login" className="mt-4 inline-block rounded-md bg-black px-3 py-2 text-sm font-medium text-white hover:bg-black/85">
            Go to sign in
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="mt-6 space-y-4 rounded-lg border border-black/10 bg-white/80 p-5">
          <label className="block text-sm">
            <span className="text-black/70">Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-md border border-black/20 bg-white px-3 py-2"
              placeholder="you@example.com"
            />
          </label>
          <label className="block text-sm">
            <span className="text-black/70">Password</span>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-md border border-black/20 bg-white px-3 py-2"
              placeholder="At least 8 characters"
            />
          </label>
          <label className="block text-sm">
            <span className="text-black/70">Confirm password</span>
            <input
              type="password"
              required
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              className="mt-1 w-full rounded-md border border-black/20 bg-white px-3 py-2"
            />
          </label>
          {error ? <p className="text-sm text-red-700">{error}</p> : null}
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-md bg-black px-3 py-2 text-sm font-medium text-white hover:bg-black/85 disabled:opacity-50"
          >
            {busy ? "Creating your account…" : "Create account"}
          </button>
          <p className="text-center text-sm text-black/55">
            Already have an account?{" "}
            <Link href="/login" className="underline hover:text-black">
              Sign in
            </Link>
          </p>
        </form>
      )}
    </main>
  );
}
