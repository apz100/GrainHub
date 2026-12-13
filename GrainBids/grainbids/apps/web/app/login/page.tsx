"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ensureOrg, getSession, isAuthConfigured, signInWithEmail } from "@/lib/auth";

/** Sign in — Supabase Auth (email + password), then /account. */
export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (!isAuthConfigured()) {
      setError("Sign-in is not set up yet — Supabase Auth is not configured. Check back soon.");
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

  if (typeof window !== "undefined" && getSession()) {
    router.push("/account");
  }

  return (
    <main className="mx-auto w-full max-w-md px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-black/50">GrainBids / Sign in</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight">Sign in</h1>
      <p className="mt-2 text-sm text-black/65">
        Sign in to your GrainBids account to manage your bundle and billing.
      </p>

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
          />
        </label>
        {error ? <p className="text-sm text-red-700">{error}</p> : null}
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-md bg-black px-3 py-2 text-sm font-medium text-white hover:bg-black/85 disabled:opacity-50"
        >
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <p className="text-center text-sm text-black/55">
          No account yet?{" "}
          <Link href="/signup" className="underline hover:text-black">
            Create one — it&apos;s free
          </Link>
        </p>
      </form>
    </main>
  );
}
