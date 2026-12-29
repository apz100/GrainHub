"use client";

import { FormEvent, useState } from "react";

import { API_BASE } from "@/lib/api";
import { SHOW_FUTURES } from "@/lib/features";
import ConfirmDropdownInput from "./confirm-dropdown-input";

type FormStatus = "idle" | "submitting" | "success" | "error";

/** Turn API validation detail into a plain sentence, never raw jargon. */
function plainError(detail: unknown): string {
  const raw =
    (detail as { detail?: unknown } | null)?.detail;
  const msg = Array.isArray(raw)
    ? String((raw[0] as { msg?: unknown })?.msg || "")
    : typeof raw === "string"
      ? raw
      : "";
  const clean = msg.replace(/^Value error,\s*/i, "").trim();
  if (/valid email/i.test(clean)) return "That email address doesn't look right — check it and try again.";
  if (/consent/i.test(clean)) return "Please tick the consent box so we can email you the report.";
  return clean && clean.length < 140
    ? clean
    : "Signup could not be completed. Please check the form and try again.";
}

export default function MarketReportSignup({
  signupSource = "homepage_market_report",
}: {
  signupSource?: string;
}) {
  const [status, setStatus] = useState<FormStatus>("idle");
  const [message, setMessage] = useState("");
  const [town, setTown] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // Capture the form element BEFORE any await: React nulls
    // event.currentTarget once the handler yields, so reading it after
    // the fetch throws "null is not an object (evaluating
    // 'e.currentTarget.reset')" — which turned a successful signup
    // into an error message (Adam, Dec 28).
    const formElement = event.currentTarget;
    const form = new FormData(formElement);

    if (!String(form.get("location_label") || "").trim() && !String(form.get("county") || "").trim()) {
      setStatus("error");
      setMessage("Add your town or county so we can show bids near you.");
      return;
    }
    if (form.get("consent") !== "on") {
      setStatus("error");
      setMessage("Please tick the consent box so we can email you the report.");
      formElement.querySelector<HTMLInputElement>('input[name="consent"]')?.focus();
      return;
    }

    setStatus("submitting");
    setMessage("");
    const payload = {
      email: String(form.get("email") || ""),
      first_name: String(form.get("first_name") || ""),
      region: String(form.get("location_label") || "") || "Eastern Ontario",
      location_label: String(form.get("location_label") || ""),
      county: String(form.get("county") || ""),
      postal_code: String(form.get("postal_code") || ""),
      radius_km: Number(form.get("radius_km") || 80),
      audience: String(form.get("audience") || "farmer"),
      signup_source: signupSource,
      consent: form.get("consent") === "on",
      website: String(form.get("website") || ""),
    };

    try {
      const response = await fetch(`${API_BASE}/api/newsletter/subscribers`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!response.ok) {
        const detail = await response.json().catch(() => null);
        throw new Error(plainError(detail));
      }
      setStatus("success");
      // Subscriber is stored immediately (single opt-in, status
      // "active"). No welcome email is sent, so say plainly when the
      // first report comes instead of leaving people guessing.
      setMessage("You're on the list — your first market report arrives on the next morning send.");
      formElement.reset();
      setTown("");
    } catch (error) {
      setStatus("error");
      setMessage(
        error instanceof TypeError
          ? "Could not reach GrainBids — check your connection and try again."
          : error instanceof Error
            ? error.message
            : "Signup could not be completed. Please try again.",
      );
    }
  }

  return (
    <section id="market-report" className="scroll-mt-20 rounded-[2rem] bg-field-900 p-5 text-cream shadow-lift sm:p-10">
      <div className="grid gap-8 lg:grid-cols-[1fr_1.1fr] lg:items-center">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-wheat">Free daily market report</p>
          <h2 className="mt-3 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
            The daily market report, free, every morning.
          </h2>
          <p className="mt-3 max-w-xl text-sm leading-6 text-cream/75">
            Every morning: best bids near you (add your town or postal code)
            {SHOW_FUTURES ? ", futures settlements," : ""} and every new data
            release with its visual.
            Free. Unsubscribe anytime.
          </p>
        </div>

        <form onSubmit={submit} className="grid gap-3" aria-label="Join the GrainBids market report">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="grid gap-1 text-xs text-cream/70">
              First name
              <input
                name="first_name"
                autoComplete="given-name"
                className="w-full min-w-0 rounded-md border border-cream/20 bg-cream px-3 py-2.5 text-base text-field-900 outline-none focus:border-brass/60 sm:text-sm"
              />
            </label>
            <label className="grid gap-1 text-xs text-cream/70">
              Email address
              <input
                name="email"
                type="email"
                autoComplete="email"
                required
                className="w-full min-w-0 rounded-md border border-cream/20 bg-cream px-3 py-2.5 text-base text-field-900 outline-none focus:border-brass/60 sm:text-sm"
              />
            </label>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="grid gap-1 text-xs text-cream/70">
              Town (or county below)
              <ConfirmDropdownInput name="location_label" value={town} onChange={setTown}
                autoComplete="address-level2" placeholder="e.g. Russell, ON" ariaLabel="Town (optional, for bids near you)"
                className="w-full min-w-0 rounded-md border border-cream/20 bg-cream px-3 py-2.5 text-base text-field-900 outline-none focus:border-brass/60 sm:text-sm" />
            </label>
            <label className="grid gap-1 text-xs text-cream/70">
              County (or town above)
              <input name="county" autoComplete="address-level2" placeholder="e.g. Norfolk County"
                className="w-full min-w-0 rounded-md border border-cream/20 bg-cream px-3 py-2.5 text-base text-field-900 outline-none focus:border-brass/60 sm:text-sm" />
            </label>
            <label className="grid gap-1 text-xs text-cream/70">
              Postal / ZIP (optional)
              <input name="postal_code" autoComplete="postal-code"
                className="w-full min-w-0 rounded-md border border-cream/20 bg-cream px-3 py-2.5 text-base text-field-900 outline-none focus:border-brass/60 sm:text-sm" />
            </label>
            <label className="grid gap-1 text-xs text-cream/70">
              Haul radius
              <select name="radius_km" defaultValue="80"
                className="w-full min-w-0 rounded-md border border-cream/20 bg-cream px-3 py-2.5 text-base text-field-900 outline-none focus:border-brass/60 sm:text-sm">
                <option value="50">50 km</option><option value="80">80 km</option><option value="100">100 km</option>
                <option value="200">200 km</option><option value="300">300 km</option>
              </select>
            </label>
          </div>

          <label className="grid gap-1 text-xs text-cream/70">
            I work primarily as a
            <select
              name="audience"
              defaultValue="farmer"
              className="w-full min-w-0 rounded-md border border-cream/20 bg-cream px-3 py-2.5 text-base text-field-900 outline-none focus:border-brass/60 sm:text-sm"
            >
              <option value="farmer">Farmer</option>
              <option value="grain_business">Grain business</option>
              <option value="ag_professional">Agricultural professional</option>
              <option value="other">Other</option>
            </select>
          </label>

          <label className="hidden" aria-hidden="true">
            Website
            <input name="website" tabIndex={-1} autoComplete="off" />
          </label>

          {/* No native `required`: its prompt can land off-screen on
              mobile and the tap looks dead. We validate in submit()
              and show a plain message + focus this box instead. */}
          <label className="flex cursor-pointer items-start gap-3 rounded-md border border-cream/25 bg-cream/10 p-3 text-sm leading-6 text-cream/90">
            <input name="consent" type="checkbox" className="mt-1 h-5 w-5 shrink-0 accent-wheat" />
            <span>I agree to receive the GrainBids market report and related product updates. I can unsubscribe at any time.</span>
          </label>

          <button
            type="submit"
            disabled={status === "submitting" || status === "success"}
            className="rounded-md bg-brass/70 px-5 py-2.5 text-sm font-medium text-field-900 transition hover:bg-wheat/80 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {status === "submitting" ? "Joining…" : status === "success" ? "You're on the list" : "Send me the market report"}
          </button>

          {message ? (
            <p className={`text-sm ${status === "error" ? "text-red-300" : "text-field-200"}`} role="status">
              {message}
            </p>
          ) : null}
        </form>
      </div>
    </section>
  );
}
