"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import ConfirmDropdownInput from "../_components/confirm-dropdown-input";
import CompanyTown from "../_components/company-town";
import { knownPlace } from "../best-bids/best-bids-search";
import {
  directoryFacets,
  filterCompanies,
  type CompanySort,
  type CompanySummary,
} from "./companies-directory";

const PAGE_SIZE = 24;
const SEARCH_PAGE_SIZE = 50;

type SearchBidRow = {
  id: string;
  display_label: string;
  commodity_name: string;
  delivery_label: string | null;
  cash_price_bu: number | null;
  basis: number | null;
  basis_only: boolean;
  currency: string | null;
  captured_at: string | null;
};

type SearchPayload = {
  rows: SearchBidRow[];
  total_count: number;
  truncated: boolean;
};

function capturedText(raw: string | null): string | null {
  if (!raw) return null;
  const date = new Date(raw);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleDateString("en-CA", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "America/Toronto",
  });
}

export default function CompaniesClient({
  companies,
  majorBuyers,
  failed,
  initialQuery = "",
}: {
  companies: CompanySummary[];
  majorBuyers: string[];
  failed: boolean;
  initialQuery?: string;
}) {
  const [query, setQuery] = useState(initialQuery);
  const [country, setCountry] = useState("");
  const [regionId, setRegionId] = useState("");
  const [grains, setGrains] = useState<string[]>([]);
  const [sort, setSort] = useState<CompanySort>("name");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [searchResults, setSearchResults] = useState<SearchPayload | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchShown, setSearchShown] = useState(SEARCH_PAGE_SIZE);

  // Full-set company/town search (AgriCharts fix, 2026-12-28): the
  // directory below is built from top-cash pools, so typed searches
  // also query every fresh bid server-side — AgriCharts and Farm
  // Market News rows included, basis-only rows labelled.
  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setSearchResults(null);
      setSearching(false);
      return;
    }
    let cancelled = false;
    setSearching(true);
    const timer = setTimeout(() => {
      fetch(
        `${API_BASE}/api/normalized-prices/text-search?q=${encodeURIComponent(q)}&limit=200`,
        { headers: buildApiHeaders() }
      )
        .then((res) => (res.ok ? res.json() : null))
        .then((payload: SearchPayload | null) => {
          if (!cancelled) {
            setSearchResults(payload);
            setSearching(false);
          }
        })
        .catch(() => {
          if (!cancelled) setSearching(false);
        });
    }, 150);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query]);

  const facets = useMemo(() => directoryFacets(companies), [companies]);
  const visible = useMemo(
    () => filterCompanies(companies, { query, country, regionId, commodities: grains, sort }),
    [companies, query, country, regionId, grains, sort]
  );
  const shown = showAll ? visible : visible.slice(0, PAGE_SIZE);
  const filtersOn = Boolean(query || country || regionId || grains.length > 0);

  useEffect(() => {
    setShowAll(false);
    setExpanded(null);
    setSearchShown(SEARCH_PAGE_SIZE);
  }, [query, country, regionId, grains, sort]);

  const stats = useMemo(
    () => ({
      companies: companies.length,
      deliveryPoints: companies.reduce((n, c) => n + c.locationCount, 0),
      bids: companies.reduce((n, c) => n + c.bidCount, 0),
      regions: facets.regions.length,
    }),
    [companies, facets]
  );

  function clearFilters() {
    setQuery("");
    setCountry("");
    setRegionId("");
    setGrains([]);
  }

  function jumpToCompany(name: string) {
    clearFilters();
    setQuery(name);
    document
      .getElementById("company-directory")
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 sm:py-12">
      <section className="rounded-[2rem] bg-field-900 px-5 py-8 text-cream shadow-card sm:px-8 sm:py-10">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-wheat">Coverage</p>
        <h1 className="mt-2 font-serif text-3xl tracking-tight sm:text-5xl">
          Grain buyers we track
        </h1>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-cream/75 sm:text-base">
          {stats.companies > 0
            ? "Every company below has fresh public cash bids on today's board. Parent companies only — branches and facilities sit under their company, and regional averages never appear here. Search a company or town, or filter by country, region, and grain."
            : "The company list appears once real bids respond — nothing is shown until then."}
        </p>
        {stats.companies > 0 ? (
          <dl className="mt-7 grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[
              [`${stats.companies}`, "grain companies"],
              [`${stats.deliveryPoints}`, "delivery points on today's board"],
              [`${stats.bids}`, "bids on today's board"],
              [`${stats.regions}`, "regions with fresh bids"],
            ].map(([value, label]) => (
              <div key={label} className="flex flex-col rounded-2xl bg-cream/10 px-4 py-4">
                <dt className="order-2 mt-1 text-xs leading-5 text-cream/65">{label}</dt>
                <dd className="order-1 font-serif text-3xl tracking-tight">{value}</dd>
              </div>
            ))}
          </dl>
        ) : null}
      </section>

      {failed ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5 text-sm text-field-900">
          Could not load bids — the board may be waking up.{" "}
          <Link className="font-semibold underline" href="/companies">
            Retry
          </Link>
        </section>
      ) : null}

      <section id="company-directory" aria-label="Company directory" className="mt-8 scroll-mt-24">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <p className="gb-eyebrow">Directory</p>
            <h2 className="mt-1 font-serif text-2xl tracking-tight text-field-900 sm:text-3xl">
              Find a buyer
            </h2>
          </div>
          <p className="text-sm text-ink/55" role="status">
            {visible.length} of {companies.length} companies
            {filtersOn ? " match" : " on today's board"}
          </p>
        </div>

        <div className="mt-5 rounded-card border border-field-900/10 bg-cream/90 p-4 shadow-card sm:p-5">
          <div className="block">
            <span className="text-sm font-semibold text-field-900">
              Search company or town
            </span>
            <span className="mt-1 block">
              <ConfirmDropdownInput
                value={query}
                onChange={setQuery}
                placeholder="Great Lakes Grain · Wyoming · Kokomo"
                ariaLabel="Search company or town"
                className="min-h-[3rem] w-full rounded-lg border border-field-900/20 bg-cream px-3 py-3 pr-20 text-base"
                extraSuggestions={companies.map((c) => ({
                  label: c.name,
                  detail: "Company — tap to see its bids",
                }))}
                onPickPlace={(c) => {
                  window.location.href = `/best-bids?place=${encodeURIComponent(c.label)}&radius=50`;
                }}
                trailing={
                  query ? (
                    <button
                      type="button"
                      onClick={() => setQuery("")}
                      className="absolute right-2 top-1/2 z-10 min-h-[2.5rem] -translate-y-1/2 rounded-full border border-field-900/20 bg-field-50 px-3 text-sm font-semibold text-field-900"
                    >
                      Clear
                    </button>
                  ) : null
                }
              />
            </span>
          </div>
          <button
            type="button"
            onClick={() => {
              (document.activeElement as HTMLElement | null)?.blur();
              const q = query.trim();
              // A town (Simcoe) or a search with no direct bids goes
              // to nearby radius results, never a 0-bids dead end.
              const town = knownPlace(q);
              const noDirect =
                searchResults !== null && searchResults.rows.length === 0 && visible.length === 0;
              if (q && (town || noDirect)) {
                window.location.href = `/best-bids?place=${encodeURIComponent(town?.label ?? q)}&radius=50`;
                return;
              }
              document
                .getElementById("search-results")
                ?.scrollIntoView({ behavior: "smooth", block: "start" });
            }}
            className="mt-3 inline-flex min-h-[3rem] w-full items-center justify-center rounded-full bg-wheat px-6 py-3 text-base font-bold text-field-900 shadow-card transition hover:brightness-105 sm:w-auto"
          >
            Search
          </button>
          {query.trim().length >= 2 ? (
            <p className="mt-2 text-sm text-ink/60" role="status">
              {searching
                ? "Searching…"
                : searchResults
                  ? `${searchResults.total_count} bid${searchResults.total_count === 1 ? "" : "s"} · ${visible.length} of ${companies.length} companies match`
                  : `${visible.length} of ${companies.length} companies match`}
            </p>
          ) : null}
        </div>
        <div className="mt-5 rounded-card border border-field-900/10 bg-cream/90 p-4 shadow-card sm:p-5">
          <div className="grid gap-4 lg:grid-cols-2">
            <label className="block">
              <span className="text-sm font-semibold text-field-900">Region</span>
              <select
                value={regionId}
                onChange={(e) => setRegionId(e.target.value)}
                className="mt-1 min-h-[3rem] w-full rounded-lg border border-field-900/20 bg-cream px-3 py-3 text-base lg:w-56"
              >
                <option value="">All regions</option>
                {facets.regions.map((region) => (
                  <option key={region.id} value={region.id}>
                    {region.label} ({region.count})
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="text-sm font-semibold text-field-900">Sort by</span>
              <select
                value={sort}
                onChange={(e) => setSort(e.target.value as CompanySort)}
                className="mt-1 min-h-[3rem] w-full rounded-lg border border-field-900/20 bg-cream px-3 py-3 text-base lg:w-52"
              >
                <option value="name">Company A–Z</option>
                <option value="locations">Most delivery points</option>
                <option value="bids">Most bids on the board</option>
                <option value="commodities">Most grains bid</option>
              </select>
            </label>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-2" aria-label="Country">
            {["", ...facets.countries.map((c) => c.name)].map((name) => {
              const on = country === name;
              const count = facets.countries.find((c) => c.name === name)?.count;
              return (
                <button
                  key={name || "all"}
                  type="button"
                  aria-pressed={on}
                  onClick={() => setCountry(name)}
                  className={`inline-flex min-h-[2.75rem] items-center rounded-full px-4 py-2 text-sm font-semibold ${
                    on
                      ? "bg-field-900 text-cream"
                      : "border border-field-900/20 bg-cream text-field-900/65 hover:border-field-700"
                  }`}
                >
                  {name || "Canada + U.S."}
                  {count ? ` · ${count}` : ""}
                </button>
              );
            })}
            <span className="mx-1 hidden h-6 w-px bg-field-900/10 sm:block" aria-hidden />
            <div className="flex flex-wrap gap-2" aria-label="Grains bid">
              {facets.commodities.map((grain) => {
                const on = grains.includes(grain.key);
                return (
                  <button
                    key={grain.key}
                    type="button"
                    aria-pressed={on}
                    onClick={() =>
                      setGrains(on ? grains.filter((g) => g !== grain.key) : [...grains, grain.key])
                    }
                    className={`inline-flex min-h-[2.75rem] items-center rounded-full px-4 py-2 text-sm font-semibold ${
                      on
                        ? "bg-field-700 text-cream"
                        : "border border-field-900/20 bg-cream text-field-900/65 hover:border-field-700"
                    }`}
                  >
                    {grain.label} · {grain.count}
                  </button>
                );
              })}
            </div>
            {filtersOn ? (
              <button
                type="button"
                onClick={clearFilters}
                className="ml-auto inline-flex min-h-[2.75rem] items-center px-2 text-sm font-semibold text-field-700 underline-offset-4 hover:underline"
              >
                Clear filters
              </button>
            ) : null}
          </div>
        </div>

        {query.trim().length >= 2 ? (
          <section id="search-results" aria-label="All bids matching your search" className="mt-5 scroll-mt-24">
            <p className="text-sm font-medium leading-6 text-ink/70" role="status">
              {searching
                ? "Searching every fresh bid…"
                : searchResults
                  ? `${searchResults.total_count} bid${searchResults.total_count === 1 ? "" : "s"} match “${query.trim()}” across all boards — showing ${Math.min(searchShown, searchResults.rows.length)} of ${searchResults.rows.length}${searchResults.truncated ? ` (first ${searchResults.rows.length} loaded)` : ""}`
                  : "Search unavailable right now."}
            </p>
            {searchResults && searchResults.rows.length > 0 ? (
              <>
                <ul className="mt-3 divide-y divide-field-900/5 rounded-card border border-field-900/10 bg-cream px-4 shadow-card sm:px-5">
                  {searchResults.rows.slice(0, searchShown).map((row) => (
                    <li
                      key={row.id}
                      className="py-4 sm:flex sm:items-center sm:justify-between sm:gap-4 sm:py-3"
                    >
                      <span className="block min-w-0">
                        <CompanyTown label={row.display_label} className="text-[0.95rem]" />
                        <span className="mt-1 block text-[0.8125rem] leading-5 text-ink/60">
                          {row.commodity_name}
                          {row.delivery_label ? ` · ${row.delivery_label} delivery` : ""}
                          {row.captured_at
                            ? ` · captured ${capturedText(row.captured_at) ?? ""}`
                            : ""}
                        </span>
                      </span>
                      <span className="mt-2 flex flex-wrap items-baseline gap-x-3 gap-y-1 sm:mt-0 sm:shrink-0 sm:flex-col sm:items-end sm:gap-0 sm:text-right">
                        {row.cash_price_bu != null ? (
                          <span className="text-lg font-bold leading-6 tabular-nums text-field-900 sm:text-base">
                            ${row.cash_price_bu.toFixed(2)}
                            <span className="text-xs font-semibold text-ink/55">
                              /bu {row.currency ?? ""}
                            </span>
                          </span>
                        ) : (
                          <span className="text-sm font-semibold leading-6 text-ink/60">
                            Basis only — no cash posted
                          </span>
                        )}
                        <span className="text-[0.8125rem] font-semibold leading-5 tabular-nums text-ink/60 sm:mt-0.5 sm:text-xs">
                          {row.basis == null
                            ? "Basis —"
                            : `${row.basis >= 0 ? "+" : ""}${row.basis.toFixed(2)} basis`}
                        </span>
                      </span>
                    </li>
                  ))}
                </ul>
                {searchShown < searchResults.rows.length ? (
                  <button
                    type="button"
                    onClick={() => setSearchShown(searchShown + SEARCH_PAGE_SIZE)}
                    className="mt-3 min-h-[3rem] w-full rounded-card border border-field-900/10 bg-cream px-6 py-3 text-sm font-semibold text-field-700 shadow-card hover:bg-field-50"
                  >
                    Show more bids ({searchResults.rows.length - searchShown} more loaded)
                  </button>
                ) : null}
              </>
            ) : !searching && searchResults && searchResults.rows.length === 0 ? (
              <p className="mt-3 rounded-card border border-field-900/10 bg-cream p-4 text-sm text-field-900/70 shadow-card">
                No fresh bids match “{query.trim()}” on today&apos;s board.
                <span className="mt-3 flex flex-wrap gap-2">
                  {[50, 100].map((r) => (
                    <a key={r}
                      href={`/best-bids?place=${encodeURIComponent(query.trim())}&radius=${r}`}
                      className="inline-flex min-h-[2.75rem] items-center rounded-full bg-field-700 px-4 py-2 text-sm font-semibold text-cream">
                      Bids within {r} km of {query.trim()}
                    </a>
                  ))}
                </span>
              </p>
            ) : null}
          </section>
        ) : null}

        {visible.length === 0 ? (
          <section className="gb-card mt-5 p-6 text-sm text-field-900/70">
            {companies.length === 0
              ? "No companies to show yet — fresh bids have not responded."
              : searchResults && searchResults.rows.length > 0
              ? "No directory companies match — matching bids are listed above."
              : "No companies match. Try a different town, or clear a filter."}
            {filtersOn ? (
              <>
                {" "}
                <button
                  type="button"
                  onClick={clearFilters}
                  className="font-semibold text-field-700 underline-offset-4 hover:underline"
                >
                  Clear filters
                </button>
              </>
            ) : null}
          </section>
        ) : (
          <ul className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {shown.map((company) => {
              const open = expanded === company.name;
              const captured = capturedText(company.latestCaptured);
              return (
                <li
                  key={company.name}
                  className="flex flex-col rounded-card border border-field-900/10 bg-cream p-5 shadow-card"
                >
                  <h3 className="font-sans text-lg font-bold leading-snug tracking-tight text-field-900">
                    {company.name}
                  </h3>
                  <p className="mt-1 text-xs leading-5 text-ink/55">
                    {[
                      company.regions.map((r) => r.label).join(" · ") ||
                        company.countries.join(" · "),
                      company.currencies.join(" / "),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                  <p className="mt-3 text-sm text-ink/70">
                    {company.locationCount} delivery point
                    {company.locationCount === 1 ? "" : "s"} · {company.bidCount} bid
                    {company.bidCount === 1 ? "" : "s"} on today&apos;s board
                  </p>
                  {company.commodityLabels.length > 0 ? (
                    <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Grains bid">
                      {company.commodityLabels.map((label) => (
                        <li
                          key={label}
                          className="rounded-full bg-field-50 px-2.5 py-1 text-xs font-semibold text-field-700"
                        >
                          {label}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  {company.towns.length > 0 ? (
                    <p className="mt-3 text-sm leading-6 text-ink/60">
                      {company.towns.slice(0, 4).join(" · ")}
                      {company.towns.length > 4
                        ? ` · +${company.towns.length - 4} more`
                        : ""}
                    </p>
                  ) : null}

                  <button
                    type="button"
                    aria-expanded={open}
                    onClick={() => setExpanded(open ? null : company.name)}
                    className="mt-4 self-start text-sm font-semibold text-field-700 underline-offset-4 hover:underline"
                  >
                    {open ? "Hide best bids" : "Best bids + towns"}
                  </button>

                  {open ? (
                    <div className="mt-3 border-t border-field-900/5 pt-3">
                      {company.bestBids.length > 0 ? (
                        <ul className="divide-y divide-field-900/5">
                          {company.bestBids.map((bid) => (
                            <li
                              key={`${bid.commodity}-${bid.currency ?? ""}`}
                              className="flex items-center justify-between gap-3 py-2.5"
                            >
                              <span className="min-w-0">
                                <CompanyTown label={bid.label} className="text-sm" />
                                <span className="mt-0.5 block text-xs text-ink/55">
                                  {bid.commodityLabel}
                                  {bid.delivery ? ` · ${bid.delivery} delivery` : ""}
                                </span>
                              </span>
                              <span className="shrink-0 text-right">
                                <span className="block font-bold tabular-nums text-field-900">
                                  ${bid.cash.toFixed(2)}
                                  <span className="text-xs font-semibold text-ink/55">
                                    /bu {bid.currency ?? ""}
                                  </span>
                                </span>
                                <span
                                  className={`mt-0.5 block text-xs font-semibold tabular-nums ${
                                    bid.basis != null && bid.basis >= 0
                                      ? "text-field-700"
                                      : "text-ink/55"
                                  }`}
                                >
                                  {bid.basis == null
                                    ? "Basis —"
                                    : `${bid.basis >= 0 ? "+" : ""}${bid.basis.toFixed(2)} basis`}
                                </span>
                              </span>
                            </li>
                          ))}
                        </ul>
                      ) : null}
                      {company.towns.length > 0 ? (
                        <p className="mt-3 text-xs leading-5 text-ink/55">
                          <span className="font-semibold text-field-900">
                            Towns on today&apos;s board:
                          </span>{" "}
                          {company.towns.join(" · ")}
                        </p>
                      ) : null}
                      {captured ? (
                        <p className="mt-2 text-xs text-ink/50">Latest bid captured {captured}.</p>
                      ) : null}
                      <Link
                        href="/best-bids"
                        className="mt-3 inline-block text-sm font-semibold text-field-700 underline-offset-4 hover:underline"
                      >
                        Compare their bids →
                      </Link>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}

        {visible.length > PAGE_SIZE ? (
          <button
            type="button"
            onClick={() => setShowAll(!showAll)}
            className="mt-5 w-full rounded-card border border-field-900/10 bg-cream px-6 py-4 text-sm font-semibold text-field-700 shadow-card hover:bg-field-50"
          >
            {showAll ? "Show fewer companies" : `Show all ${visible.length} companies`}
          </button>
        ) : null}

        <p className="mt-8 text-xs leading-5 text-ink/50">
          Companies appear from fresh public bids on today&apos;s board, so the list
          changes as boards update. Delivery-point and bid counts are what is on the
          board right now, not a company&apos;s full network. Cash prices are labelled
          CAD or USD and never converted — confirm the bid with the buyer before hauling.
        </p>
        <p className="mt-4 text-sm">
          <Link
            href="/best-bids"
            className="font-semibold text-field-700 underline-offset-4 hover:underline"
          >
            Search best bids by radius →
          </Link>
        </p>
      </section>
      {majorBuyers.length > 0 ? (
        <section aria-label="Major grain buyers on today's board" className="mt-12 text-center">
          <h2 className="font-serif text-2xl tracking-tight text-field-900 sm:text-4xl">
            Major grain buyers, one simple search
          </h2>
          <p className="mx-auto mt-2 max-w-2xl text-sm leading-6 text-ink/65">
            Bids from {stats.companies} companies on today&apos;s board — well-known grain
            companies, regional cooperatives, and local elevators across Canada and the
            U.S., compared without checking buyer websites one by one. Tap a buyer to
            find them in the directory.
          </p>
          <ul
            aria-label="Grain buyers"
            className="mx-auto mt-6 grid max-w-5xl grid-cols-2 gap-px overflow-hidden rounded-2xl border border-field-900/10 bg-field-900/10 shadow-sm sm:grid-cols-3 lg:grid-cols-6"
          >
            {majorBuyers.map((name) => (
              <li key={name}>
                <button
                  type="button"
                  onClick={() => jumpToCompany(name)}
                  className="flex min-h-[4.25rem] w-full items-center justify-center bg-cream px-4 py-3 text-center font-sans text-[0.95rem] font-semibold leading-snug tracking-tight text-field-900 transition hover:bg-field-50"
                >
                  {name}
                </button>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-ink/50">
            Parent companies from fresh public bids captured today — the board changes as
            boards update.
          </p>
        </section>
      ) : null}

    </main>
  );
}
