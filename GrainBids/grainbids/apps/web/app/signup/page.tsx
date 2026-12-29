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
import { ensureOrg, getSession, isAuthConfigured, signUpWithEmail } from "@/lib/auth";

/**
 * Sign up — creates a free GrainBids account (email + password)
 * and provisions the API org for it (one account = one org).
 * The account itself is free; the BidsPro founding trial starts
 * at checkout on /account, not here.
 */
export default function SignupPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [county, setCounty] = useState("");
  const [town, setTown] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [needsConfirmation, setNeedsConfirmation] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (getSession() && !needsConfirmation) router.replace("/account");
  }, [needsConfirmation, router]);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setNeedsConfirmation(false);
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (!town.trim() && !county.trim()) {
      setError("Add your town or county so we can show bids near you.");
      return;
    }
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    if (!isAuthConfigured()) {
      setError("Sign-up is not set up yet. Check back soon.");
      return;
    }
    setBusy(true);
    try {
      const { session, needsConfirmation: confirmNeeded } = await signUpWithEmail(
        email.trim(),
        password,
        county.trim() || undefined,
        town.trim() || undefined,
      );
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

  return (
    <AuthShell
      eyebrow="GrainBids / Sign up"
      title="Start with the bid."
      intro="Create a free account for saved searches, watchlists, alerts, and BidsPro when you are ready."
    >
      {needsConfirmation ? (
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-field-700">
            One last step
          </p>
          <h2 className="mt-2 font-serif text-3xl tracking-tight text-field-900">
            Check your inbox
          </h2>
          <p className="mt-3 text-[15px] leading-7 text-ink/65">
            We sent a confirmation link to <strong className="text-ink">{email}</strong>.
            Click it, then sign in — your free account will be ready.
          </p>
          <Link href="/login" className={`${authPrimaryClass} mt-6`}>
            Go to sign in
          </Link>
        </div>
      ) : (
        <>
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-field-700">
            Free account
          </p>
          <h2 className="mt-2 font-serif text-3xl tracking-tight text-field-900">
            Create your account
          </h2>
          <p className="mt-2 text-sm leading-6 text-field-900/65">
            No card to sign up. BidsPro is separate, with a 30-day founding trial at checkout.
          </p>

          <form onSubmit={onSubmit} className="mt-7 space-y-5" noValidate>
            <div>
              <label htmlFor="signup-email" className="text-sm font-semibold text-field-900">
                Email
              </label>
              <input
                id="signup-email"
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
                <label htmlFor="signup-password" className="text-sm font-semibold text-field-900">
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
                id="signup-password"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={authInputClass}
                placeholder="At least 8 characters"
                aria-describedby="signup-password-help"
              />
              <p id="signup-password-help" className="mt-1.5 text-xs text-ink/50">
                Use at least 8 characters.
              </p>
            </div>
            <div>
              <label htmlFor="signup-confirm" className="text-sm font-semibold text-field-900">
                Confirm password
              </label>
              <input
                id="signup-confirm"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                required
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                className={authInputClass}
              />
            </div>
            <div>
              <label htmlFor="signup-town" className="text-sm font-semibold text-field-900">
                Town
              </label>
              <input
                id="signup-town"
                type="text"
                autoComplete="address-level2"
                value={town}
                onChange={(e) => setTown(e.target.value)}
                className={authInputClass}
                placeholder="e.g. Delhi, ON"
              />
            </div>
            <div>
              <label htmlFor="signup-county" className="text-sm font-semibold text-field-900">
                County
              </label>
              <input
                id="signup-county"
                type="text"
                autoComplete="address-level2"
                value={county}
                onChange={(e) => setCounty(e.target.value)}
                className={authInputClass}
                placeholder="e.g. Norfolk County"
              />
              <p className="mt-1.5 text-xs text-ink/50">
                Town or county — at least one, so we can show bids near you.
              </p>
            </div>
            <AuthError message={error} />
            <button type="submit" disabled={busy} className={authPrimaryClass}>
              {busy ? "Creating your account…" : "Create free account"}
            </button>
          </form>

          <p className="mt-6 rounded-2xl bg-field-50 p-4 text-sm leading-6 text-field-900/70 ring-1 ring-field-200">
            Already have an account?{" "}
            <Link href="/login" className="font-bold text-field-700 underline-offset-4 hover:underline">
              Sign in
            </Link>
          </p>
        </>
      )}
    </AuthShell>
  );
}
