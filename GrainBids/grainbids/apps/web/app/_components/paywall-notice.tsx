import Link from "next/link";

/**
 * Shown on a gated page when the API answers 402 (Payment
 * Required): the visitor is signed in (or on the free plan) but
 * the feature needs a bundle that includes `silo`.
 */
export default function PaywallNotice({
  siloLabel,
  feature,
}: {
  siloLabel: string;
  feature: string;
}) {
  return (
    <div className="rounded-lg border border-field-900/15 bg-cream/80 p-5 backdrop-blur">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">Paid feature</p>
      <h2 className="mt-1 text-lg font-semibold">{feature} needs {siloLabel}</h2>
      <p className="mt-2 text-sm text-field-900/65">
        {feature} is part of {siloLabel}. The best bids, market search,
        research pages and a sample newsletter stay free for everyone —
        this one needs a bundle.
      </p>
      <div className="mt-4 flex flex-wrap gap-3">
        <Link
          href="/pricing"
          className="rounded-md bg-field-900 px-3 py-2 text-sm font-medium text-cream hover:bg-field-900/85"
        >
          See bundles
        </Link>
        <Link
          href="/login"
          className="rounded-md border border-field-900/20 bg-cream/80 px-3 py-2 text-sm hover:border-field-900/40"
        >
          Sign in
        </Link>
      </div>
    </div>
  );
}
