"use client";

// Homepage "Search every bid" box with the shared confirm
// dropdown (Adam 2026-12-28, dropdown everywhere): tap a company
// to see its bids, tap a town/address to confirm it and see bids
// within 50 km. Plain submit still lands on Bids Search.

import { useState } from "react";
import ConfirmDropdownInput from "./confirm-dropdown-input";

export default function HomepageSearch({ companies }: { companies: string[] }) {
  const [query, setQuery] = useState("");
  return (
    <form action="/companies" method="get" role="search" className="flex flex-col gap-3 sm:flex-row">
      <label htmlFor="homepage-search-input" className="sr-only">
        Search company or town
      </label>
      <div className="relative min-w-0 flex-1">
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.5"
          strokeLinecap="round"
          className="pointer-events-none absolute left-5 top-1/2 z-10 h-5 w-5 -translate-y-1/2 text-field-700"
        >
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.5-3.5" />
        </svg>
        <ConfirmDropdownInput
          id="homepage-search-input"
          name="q"
          value={query}
          onChange={setQuery}
          placeholder="Search company or town…"
          ariaLabel="Search company or town"
          className="h-[52px] w-full min-w-0 rounded-2xl border border-transparent bg-cream pl-12 pr-4 text-base text-field-900 placeholder:text-ink/45 focus:border-wheat focus:outline-none focus:ring-2 focus:ring-wheat/60 sm:h-[62px]"
          extraSuggestions={companies.map((name) => ({
            label: name,
            detail: "Company — tap to see its bids",
          }))}
          onPickExtra={(name) => {
            window.location.href = `/companies?q=${encodeURIComponent(name)}`;
          }}
          onPickPlace={(c) => {
            window.location.href = `/best-bids?place=${encodeURIComponent(c.label)}&radius=50`;
          }}
        />
      </div>
      <button
        type="submit"
        className="h-[52px] shrink-0 rounded-2xl bg-wheat px-8 text-base font-bold text-field-900 transition hover:brightness-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cream/70 sm:h-[62px]"
      >
        Search
      </button>
    </form>
  );
}
