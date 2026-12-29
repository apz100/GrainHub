"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import ConfirmDropdownInput from "@/app/_components/confirm-dropdown-input";
import {
  EMPTY_QUOTE_FILTERS,
  QuoteFilters,
  QuoteRun,
  assumptionChips,
  buildQuoteParams,
  downloadFilename,
  formatQuoteDate,
  quoteSentence,
  validateQuoteFilters,
} from "./quotes-helpers";

type FacetsResponse = {
  commodities?: string[];
  locations?: string[];
  company_names?: string[];
};

type Estimate = {
  row_count: number;
  export_row_count: number;
  limit: number;
  truncated: boolean;
};

async function readError(response: Response, fallback: string): Promise<string> {
  try {
    const json = await response.json();
    return typeof json?.detail === "string" ? json.detail : fallback;
  } catch {
    return fallback;
  }
}

export default function QuotesPage() {
  const [runs, setRuns] = useState<QuoteRun[]>([]);
  const [facets, setFacets] = useState<FacetsResponse>({});
  const [filters, setFilters] = useState<QuoteFilters>(EMPTY_QUOTE_FILTERS);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [initialLoading, setInitialLoading] = useState(true);
  const [estimating, setEstimating] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [downloadingId, setDownloadingId] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [paywalled, setPaywalled] = useState(false);

  const loadRuns = useCallback(async () => {
    const response = await fetch(`${API_BASE}/api/quotes/runs?limit=25`, {
      cache: "no-store",
      headers: buildApiHeaders(),
    });
    if (response.status === 402) {
      setPaywalled(true);
      return;
    }
    if (!response.ok) throw new Error(await readError(response, "Could not load quote exports."));
    const json = await response.json();
    setRuns(Array.isArray(json.rows) ? json.rows : []);
    setPaywalled(false);
  }, []);

  const loadFacets = useCallback(async () => {
    const response = await fetch(`${API_BASE}/api/normalized-prices/facets`, {
      cache: "no-store",
      headers: buildApiHeaders(),
    });
    if (!response.ok) return;
    const json = await response.json();
    setFacets({
      commodities: Array.isArray(json.commodities) ? json.commodities : [],
      locations: Array.isArray(json.locations) ? json.locations : [],
      company_names: Array.isArray(json.company_names) ? json.company_names : [],
    });
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([loadRuns(), loadFacets()])
      .then((results) => {
        if (cancelled) return;
        const failed = results.find((result) => result.status === "rejected");
        if (failed?.status === "rejected") {
          setError(failed.reason instanceof Error ? failed.reason.message : "Could not load Quotes.");
        }
      })
      .finally(() => {
        if (!cancelled) setInitialLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [loadFacets, loadRuns]);

  const stats = useMemo(
    () => ({
      runs: runs.length,
      completed: runs.filter((run) => run.status === "completed").length,
      latest: runs[0]?.generated_at || null,
      companies: facets.company_names?.length || 0,
      locations: facets.locations?.length || 0,
    }),
    [facets, runs],
  );

  function updateFilter<K extends keyof QuoteFilters>(key: K, value: QuoteFilters[K]) {
    setFilters((current) => ({ ...current, [key]: value }));
    setEstimate(null);
    setMessage("");
  }

  async function runEstimate() {
    const validation = validateQuoteFilters(filters);
    if (validation) {
      setError(validation);
      return;
    }
    setEstimating(true);
    setError("");
    setMessage("");
    try {
      const params = buildQuoteParams(filters, false);
      const response = await fetch(`${API_BASE}/api/quotes/estimate?${params.toString()}`, {
        cache: "no-store",
        headers: buildApiHeaders(),
      });
      if (response.status === 402) {
        setPaywalled(true);
        return;
      }
      if (!response.ok) throw new Error(await readError(response, "Could not count matching bids."));
      setEstimate((await response.json()) as Estimate);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not count matching bids.");
    } finally {
      setEstimating(false);
    }
  }

  async function downloadRun(run: QuoteRun) {
    setDownloadingId(run.id);
    setError("");
    try {
      const response = await fetch(`${API_BASE}/api/quotes/runs/${run.id}/download`, {
        cache: "no-store",
        headers: buildApiHeaders(),
      });
      if (response.status === 402) {
        setPaywalled(true);
        return;
      }
      if (!response.ok) throw new Error(await readError(response, "That export file could not be downloaded."));
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = downloadFilename(run, response.headers.get("content-disposition"));
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "That export file could not be downloaded.");
    } finally {
      setDownloadingId("");
    }
  }

  async function runExport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const validation = validateQuoteFilters(filters);
    if (validation) {
      setError(validation);
      return;
    }
    setExporting(true);
    setError("");
    setMessage("");
    try {
      const params = buildQuoteParams(filters);
      const response = await fetch(`${API_BASE}/api/quotes/export?${params.toString()}`, {
        method: "POST",
        headers: buildApiHeaders(),
      });
      if (response.status === 402) {
        setPaywalled(true);
        return;
      }
      if (!response.ok) throw new Error(await readError(response, "Quote export failed."));
      const json = await response.json();
      await loadRuns();
      setMessage(`Export created with ${Number(json.row_count || 0).toLocaleString("en-CA")} rows.`);
      setEstimate({
        row_count: Number(json.row_count || 0),
        export_row_count: Number(json.row_count || 0),
        limit: 2000,
        truncated: false,
      });
      const created: QuoteRun = {
        id: String(json.quote_run_id),
        generated_at: new Date().toISOString(),
        assumptions_json: { export_format: filters.export_format, row_count: json.row_count },
        output_file_url: json.download_url || null,
        status: "completed",
      };
      if (created.id && created.id !== "undefined") await downloadRun(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Quote export failed.");
    } finally {
      setExporting(false);
    }
  }

  if (paywalled) return <BidsProGate />;

  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 sm:py-10">
      <section className="overflow-hidden rounded-[2rem] bg-field-900 text-cream shadow-lift">
        <div className="grid gap-8 p-6 sm:p-10 lg:grid-cols-[1.35fr_1fr] lg:items-end">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-wheat">BidsPro · Quotes</p>
            <h1 className="mt-3 max-w-3xl font-[family-name:var(--font-serif)] text-4xl leading-tight sm:text-5xl">
              Every bid, ready to work.
            </h1>
            <p className="mt-4 max-w-2xl text-base leading-relaxed text-cream/80">
              Export standing cash bids with company, delivery point, currency, basis and your trucking
              cost already worked into the delivered price.
            </p>
            <div className="mt-6 flex flex-wrap gap-2 text-xs font-medium">
              <span className="rounded-full bg-cream/10 px-3 py-1.5">CSV or Excel</span>
              <span className="rounded-full bg-cream/10 px-3 py-1.5">Cash price + basis</span>
              <span className="rounded-full bg-cream/10 px-3 py-1.5">Futures month only</span>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <HeroStat label="Exports shown" value={initialLoading ? "…" : String(stats.runs)} />
            <HeroStat label="Ready to download" value={initialLoading ? "…" : String(stats.completed)} />
            <HeroStat label="Companies in filters" value={stats.companies ? stats.companies.toLocaleString("en-CA") : "—"} />
            <HeroStat label="Delivery points" value={stats.locations ? stats.locations.toLocaleString("en-CA") : "—"} />
          </div>
        </div>
      </section>

      {error ? (
        <div role="alert" className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-900">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => {
              setError("");
              setInitialLoading(true);
              Promise.allSettled([loadRuns(), loadFacets()]).finally(() => setInitialLoading(false));
            }}
            className="rounded-full border border-red-300 bg-cream px-4 py-2 font-semibold"
          >
            Try again
          </button>
        </div>
      ) : null}
      {message ? (
        <p role="status" className="mt-6 rounded-2xl border border-field-600/25 bg-field-50 px-5 py-4 text-sm font-medium text-field-900">
          {message}
        </p>
      ) : null}

      <section className="mt-8 rounded-[1.75rem] border border-field-900/10 bg-cream p-5 shadow-card sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">Build an export</p>
            <h2 className="mt-2 text-2xl font-semibold text-ink">Choose the bids you need</h2>
            <p className="mt-2 max-w-3xl text-sm leading-relaxed text-field-900/60">
              Leave a filter blank to include everything. Regional averages and completed trades are
              kept out — this file contains standing cash bids only.
            </p>
          </div>
          <div className="flex rounded-full border border-field-900/15 bg-field-50 p-1" aria-label="Export format">
            {(["csv", "xlsx"] as const).map((format) => (
              <button
                key={format}
                type="button"
                aria-pressed={filters.export_format === format}
                onClick={() => updateFilter("export_format", format)}
                className={`rounded-full px-4 py-2 text-sm font-semibold transition ${
                  filters.export_format === format ? "bg-field-900 text-cream" : "text-field-900 hover:bg-cream"
                }`}
              >
                {format === "csv" ? "CSV" : "Excel"}
              </button>
            ))}
          </div>
        </div>

        <form className="mt-7" onSubmit={runExport}>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <DatalistField
              label="Grain"
              value={filters.commodity}
              options={facets.commodities || []}
              placeholder="All grains"
              listId="quote-commodities"
              onChange={(value) => updateFilter("commodity", value)}
            />
            <DatalistField
              label="Company"
              value={filters.source_name}
              options={facets.company_names || []}
              placeholder="All companies"
              listId="quote-companies"
              onChange={(value) => updateFilter("source_name", value)}
            />
            <DatalistField
              label="Delivery point"
              value={filters.location}
              options={facets.locations || []}
              placeholder="All delivery points"
              listId="quote-locations"
              onChange={(value) => updateFilter("location", value)}
            />
            <label className="block text-sm">
              <span className="text-xs font-semibold uppercase tracking-wide text-field-900/60">Captured on</span>
              <input
                type="date"
                value={filters.captured_date}
                onChange={(event) => updateFilter("captured_date", event.target.value)}
                className="mt-2 min-h-11 w-full rounded-xl border border-field-900/15 bg-cream px-3 py-2.5 text-base text-ink outline-none focus:border-field-600 focus:ring-2 focus:ring-field-600/20 sm:text-sm"
              />
              <span className="mt-1 block text-xs text-field-900/60">Blank means newest captures first.</span>
            </label>
            <MoneyField
              label="Trucking / bushel"
              value={filters.trucking_cost_bu}
              suffix="/bu"
              onChange={(value) => updateFilter("trucking_cost_bu", value)}
            />
            <MoneyField
              label="Trucking / metric tonne"
              value={filters.trucking_cost_mt}
              suffix="/MT"
              onChange={(value) => updateFilter("trucking_cost_mt", value)}
            />
            <div className="rounded-2xl bg-field-50 px-4 py-3 sm:col-span-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-field-700">Your export</p>
              <p className="mt-1 text-sm leading-relaxed text-ink">{quoteSentence(filters)}</p>
            </div>
          </div>

          <div className="mt-6 flex flex-col gap-3 border-t border-field-900/10 pt-6 sm:flex-row sm:items-center">
            <button
              type="button"
              disabled={estimating || exporting}
              onClick={runEstimate}
              className="min-h-11 rounded-full border border-field-900/20 bg-cream px-5 py-2.5 text-sm font-semibold text-field-900 transition hover:border-field-600 disabled:opacity-50"
            >
              {estimating ? "Counting bids…" : "Count matching bids"}
            </button>
            <button
              type="submit"
              disabled={exporting || estimating}
              className="min-h-11 rounded-full bg-wheat px-6 py-2.5 text-sm font-bold text-field-900 shadow-sm transition hover:brightness-95 disabled:opacity-50"
            >
              {exporting ? "Building export…" : "Create and download"}
            </button>
            <p className="text-sm text-field-900/60" aria-live="polite">
              {estimate
                ? estimate.truncated
                  ? `${estimate.row_count.toLocaleString("en-CA")} bids match; the file will contain the newest ${estimate.export_row_count.toLocaleString("en-CA")}. Narrow the filters for a complete set.`
                  : `${estimate.export_row_count.toLocaleString("en-CA")} standing cash ${estimate.export_row_count === 1 ? "bid" : "bids"} will be exported.`
                : "Count first, or create the file now. Exports are capped at the newest 2,000 matching bids."}
            </p>
          </div>
        </form>

        <div className="mt-6 grid gap-3 rounded-2xl border border-field-900/10 bg-paper p-4 text-sm text-field-900/60 sm:grid-cols-3">
          <p><strong className="text-ink">In the file:</strong> company, delivery point, grain, delivery period, currency, cash price, basis and delivered price.</p>
          <p><strong className="text-ink">Currencies stay separate:</strong> CAD and USD rows keep their source currency and are never converted or blended.</p>
          <p><strong className="text-ink">Futures month only:</strong> the contract month behind the basis is included; futures prices and changes are not.</p>
        </div>
      </section>

      <section className="mt-8 rounded-[1.75rem] border border-field-900/10 bg-cream p-5 shadow-card sm:p-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">History</p>
            <h2 className="mt-2 text-2xl font-semibold text-ink">Recent exports</h2>
          </div>
          <p className="text-sm text-field-900/60">
            {stats.latest ? `Latest ${formatQuoteDate(stats.latest)} Toronto time` : "Your downloads will appear here."}
          </p>
        </div>

        {initialLoading ? (
          <div className="mt-6 grid gap-3" aria-label="Loading recent exports">
            {[0, 1, 2].map((item) => (
              <div key={item} className="h-24 animate-pulse rounded-2xl bg-field-50" />
            ))}
          </div>
        ) : runs.length === 0 ? (
          <div className="mt-6 rounded-2xl border border-dashed border-field-900/20 bg-field-50 px-5 py-10 text-center">
            <p className="font-semibold text-ink">No quote exports yet</p>
            <p className="mx-auto mt-2 max-w-md text-sm text-field-900/60">
              Build your first file above. It will download right away and stay listed here for another copy.
            </p>
          </div>
        ) : (
          <ul className="mt-6 grid gap-3">
            {runs.map((run) => (
              <li key={run.id} className="flex flex-col gap-4 rounded-2xl border border-field-900/10 bg-paper p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-semibold text-ink">{formatQuoteDate(run.generated_at)}</p>
                    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                      run.status === "completed" ? "bg-field-100 text-field-900" : "bg-wheat/25 text-field-900"
                    }`}>
                      {run.status === "completed" ? "Ready" : "Pending"}
                    </span>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {assumptionChips(run).map((chip) => (
                      <span key={chip} className="rounded-full border border-field-900/10 bg-cream px-2.5 py-1 text-xs text-field-900/60">
                        {chip}
                      </span>
                    ))}
                  </div>
                </div>
                {run.output_file_url ? (
                  <button
                    type="button"
                    disabled={downloadingId === run.id}
                    onClick={() => downloadRun(run)}
                    className="min-h-11 shrink-0 rounded-full bg-field-900 px-5 py-2.5 text-sm font-semibold text-cream transition hover:bg-field-800 disabled:opacity-50"
                  >
                    {downloadingId === run.id ? "Downloading…" : "Download"}
                  </button>
                ) : (
                  <span className="shrink-0 text-sm text-field-900/60">No file yet</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-8 grid gap-4 md:grid-cols-3">
        <NextStep href="/best-bids" title="Search best bids" text="Find the strongest cash bid inside your haul radius." />
        <NextStep href="/watchlists" title="Watchlists" text="Save the searches you run every week." />
        <NextStep href="/alerts" title="Price alerts" text="Know when a bid reaches the price you set." />
      </section>
    </main>
  );
}

function HeroStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl bg-cream/10 p-4">
      <p className="text-2xl font-semibold">{value}</p>
      <p className="mt-1 text-xs uppercase tracking-wide text-cream/70">{label}</p>
    </div>
  );
}

function DatalistField({
  label,
  value,
  options,
  placeholder,
  listId,
  onChange,
}: {
  label: string;
  value: string;
  options: string[];
  placeholder: string;
  listId: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block text-sm">
      <span className="text-xs font-semibold uppercase tracking-wide text-field-900/60">{label}</span>
      <span className="mt-2 block">
        <ConfirmDropdownInput
          value={value}
          onChange={onChange}
          placeholder={placeholder}
          ariaLabel={label}
          places={label === "Delivery point"}
          remote={false}
          extraLimit={6}
          extraSuggestions={options.map((option) => ({
            label: option,
            detail: `${label} — tap to confirm`,
            icon: label === "Delivery point" ? "📍" : label === "Grain" ? "🌽" : "🏢",
          }))}
          className="min-h-11 w-full rounded-xl border border-field-900/15 bg-cream px-3 py-2.5 text-base text-ink outline-none placeholder:text-field-900/60/70 focus:border-field-600 focus:ring-2 focus:ring-field-600/20 sm:text-sm"
        />
      </span>
    </label>
  );
}

function MoneyField({
  label,
  value,
  suffix,
  onChange,
}: {
  label: string;
  value: string;
  suffix: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block text-sm">
      <span className="text-xs font-semibold uppercase tracking-wide text-field-900/60">{label}</span>
      <span className="relative mt-2 block">
        <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-field-900/60">$</span>
        <input
          type="number"
          inputMode="decimal"
          min="0"
          step="0.01"
          value={value}
          placeholder="0.00"
          onChange={(event) => onChange(event.target.value)}
          className="min-h-11 w-full rounded-xl border border-field-900/15 bg-cream py-2.5 pl-7 pr-14 text-base text-ink outline-none placeholder:text-field-900/60/70 focus:border-field-600 focus:ring-2 focus:ring-field-600/20 sm:text-sm"
        />
        <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs font-medium text-field-900/60">{suffix}</span>
      </span>
      <span className="mt-1 block text-xs text-field-900/60">Optional. Subtracted from cash price.</span>
    </label>
  );
}

function NextStep({ href, title, text }: { href: string; title: string; text: string }) {
  return (
    <Link href={href} className="group rounded-[1.5rem] border border-field-900/10 bg-cream p-5 shadow-card transition hover:-translate-y-0.5 hover:border-field-600/35">
      <p className="font-semibold text-field-900">{title} <span aria-hidden="true" className="text-brass transition group-hover:translate-x-0.5">→</span></p>
      <p className="mt-2 text-sm leading-relaxed text-field-900/60">{text}</p>
    </Link>
  );
}

function BidsProGate() {
  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 sm:py-10">
      <section className="overflow-hidden rounded-[2rem] bg-field-900 text-cream shadow-lift">
        <div className="grid gap-10 p-6 sm:p-10 lg:grid-cols-[1.3fr_1fr] lg:items-center">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-wheat">BidsPro · Quotes</p>
            <h1 className="mt-3 max-w-3xl font-[family-name:var(--font-serif)] text-4xl leading-tight sm:text-5xl">
              Every bid, ready to work.
            </h1>
            <p className="mt-4 max-w-2xl leading-relaxed text-cream/80">
              Quote exports are part of BidsPro. Download standing cash bids by grain, company and
              delivery point, with basis, currency and your trucking cost worked into delivered value.
            </p>
            <ul className="mt-6 grid gap-3 text-sm sm:grid-cols-2">
              {[
                "CSV and Excel exports",
                "Company and delivery point on every row",
                "Cash price and basis, CAD/USD labelled",
                "Trucking cost and delivered price",
                "Recent exports kept for re-download",
                "Futures month only — no futures prices",
              ].map((item) => (
                <li key={item} className="flex gap-2">
                  <span aria-hidden="true" className="mt-0.5 text-wheat">✓</span>
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-[1.5rem] bg-cream p-6 text-ink shadow-lift">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">BidsPro founding price</p>
            <p className="mt-3 text-3xl font-semibold">$29.99 CAD <span className="text-base font-medium text-field-900/60">/ month</span></p>
            <p className="mt-1 text-sm text-field-900/60">$19.99 USD/month or $249.99 CAD/year</p>
            <div className="mt-6 grid gap-3">
              <Link href="/pricing" className="rounded-full bg-wheat px-5 py-3 text-center text-sm font-bold text-field-900 hover:brightness-95">
                See BidsPro
              </Link>
              <Link href="/login" className="rounded-full border border-field-900/20 px-5 py-3 text-center text-sm font-semibold text-field-900 hover:border-field-600">
                Sign in
              </Link>
              <Link href="/best-bids" className="px-5 py-1 text-center text-sm font-semibold text-field-700 hover:text-field-900">
                Search best bids free →
              </Link>
            </div>
          </div>
        </div>
      </section>
    </main>
  );
}
