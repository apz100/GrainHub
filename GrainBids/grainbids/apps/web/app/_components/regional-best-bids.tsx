"use client";

import { useMemo, useState } from "react";

import {
  BID_REGIONS,
  buyerLocationLabel,
  filterHomepageBids,
  filterPlausibleBids,
  haversineKm,
  meetsHomepageCoverage,
  regionForRow,
  topPerCommodity,
  type BidRow,
} from "./bid-regions";

/**
 * Best bids by region + opt-in "bids near me" (Adam, 2026-12-12).
 *
 * Privacy: geolocation is requested only when the visitor taps the
 * button — never on page load. Coordinates stay in this component's
 * memory, are used only to rank regions by approximate distance in
 * the browser, and are never sent to the API, stored, or logged.
 * Distances are to the region centre (bid locations carry no
 * coordinates yet), so they are labelled approximate.
 */

type NearState =
  | { kind: "idle" }
  | { kind: "asking" }
  | { kind: "denied" }
  | { kind: "unavailable" }
  | { kind: "located"; lat: number; lng: number };

function money(value: number | null | undefined): string {
  return value == null || Number.isNaN(value) ? "—" : `$${value.toFixed(2)}`;
}

function capturedLabel(raw?: string | null): string {
  if (!raw) return "";
  const date = new Date(raw);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleDateString("en-CA", { month: "short", day: "numeric" });
}

function BidLine({ row }: { row: BidRow }) {
  return (
    <li className="flex items-baseline justify-between gap-3 py-2">
      <div className="min-w-0">
        <p className="truncate text-sm font-semibold text-field-900">
          {row.commodity_name ?? row.commodity ?? "Grain"}
        </p>
        <p className="truncate text-xs text-ink/55">
          {buyerLocationLabel(row) || "See full board"}
          {row.captured_at ? ` · ${capturedLabel(row.captured_at)}` : ""}
        </p>
      </div>
      <p className="shrink-0 text-base font-semibold tabular-nums">
        {money(row.cash_price_bu)}
        <span className="text-xs font-medium text-ink/55">
          /bu{row.currency ? ` ${row.currency}` : ""}
        </span>
      </p>
    </li>
  );
}

export default function RegionalBestBids({
  rows,
  mode = "regions",
}: {
  rows: BidRow[];
  /** "regions" = best bids by region; "near" = geolocation list.
      Adam's homepage order (2026-12-12): region, example basis, near you. */
  mode?: "regions" | "near";
}) {
  const [near, setNear] = useState<NearState>({ kind: "idle" });

  const byRegion = useMemo(() => {
    const grouped = new Map<string, BidRow[]>();
    // Outlier guard (see bid-regions.ts): implausible rows from a
    // source-board error never reach a regional/near-me card.
    for (const row of filterHomepageBids(filterPlausibleBids(rows))) {
      const region = regionForRow(row);
      if (!region) continue;
      const list = grouped.get(region.id) ?? [];
      list.push(row);
      grouped.set(region.id, list);
    }
    // Minimum-coverage threshold: a one-price region never renders
    // on the front page (Quebec, 2026-12-13). Applies to the
    // regional cards and the near-me list alike.
    return BID_REGIONS.map((region) => ({
      region,
      top: topPerCommodity(
        [...(grouped.get(region.id) ?? [])].sort(
          (a, b) => (b.cash_price_bu ?? 0) - (a.cash_price_bu ?? 0)
        ),
        3
      ),
    })).filter((entry) => meetsHomepageCoverage(entry.top));
  }, [rows]);

  const nearList = useMemo(() => {
    if (near.kind !== "located") return null;
    const ranked = byRegion
      .map((entry) => ({
        ...entry,
        approxKm: Math.round(haversineKm(near, entry.region.centre)),
      }))
      .sort((a, b) => a.approxKm - b.approxKm);
    return ranked;
  }, [near, byRegion]);

  function askLocation() {
    if (!("geolocation" in navigator)) {
      setNear({ kind: "unavailable" });
      return;
    }
    setNear({ kind: "asking" });
    navigator.geolocation.getCurrentPosition(
      (pos) =>
        setNear({
          kind: "located",
          lat: pos.coords.latitude,
          lng: pos.coords.longitude,
        }),
      (err) =>
        setNear({ kind: err.code === err.PERMISSION_DENIED ? "denied" : "unavailable" }),
      { timeout: 10000, maximumAge: 300000 }
    );
  }

  if (byRegion.length === 0) return null;

  if (mode === "regions") {
    // Front page shows Ontario, then U.S. Midwest — one Canadian and
    // one U.S. card, equal presence (Adam, 2026-12-13). Quebec's
    // fresh coverage is one corn row and U.S. Plains would unbalance
    // the section; both remain available to "Bids near you" when
    // they pass the coverage threshold.
    const frontPage = byRegion.filter((entry) => entry.region.homepage);
    if (frontPage.length === 0) return null;
    return (
      <section aria-labelledby="regional-bids-heading" className="mt-8 sm:mt-10">
        <p className="gb-eyebrow">By region</p>
        <h2
          id="regional-bids-heading"
          className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl"
        >
          Best bids by region
        </h2>
        <div className="mt-5 grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 24rem), 1fr))" }}>
          {frontPage.map((entry) => (
            <article key={entry.region.id} className="gb-card p-5">
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">
                {entry.region.country}
              </p>
              <h3 className="mt-1 font-serif text-xl tracking-tight text-field-900">
                {entry.region.label}
              </h3>
              <ul className="mt-2 divide-y divide-black/5">
                {entry.top.map((row, idx) => (
                  <BidLine key={row.id ?? `${entry.region.id}-${idx}`} row={row} />
                ))}
              </ul>
            </article>
          ))}
        </div>
        <p className="mt-4 text-xs leading-5 text-ink/55">
          Top fresh bid per commodity in each region, ranked within its own
          currency — CAD and USD bids are labelled, never converted or compared
          raw. A region appears only with at least three commodities of fresh bids on the board.
        </p>
      </section>
    );
  }

  return (
    <section aria-labelledby="near-bids-heading" className="mt-8 sm:mt-10">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="gb-eyebrow">Personalized</p>
          <h2
            id="near-bids-heading"
            className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl"
          >
            Bids near you
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-ink/65">
            Tap to share your location once and see the nearest regions&apos; best
            bids first. Your location stays on this device — it is never sent or
            stored.
          </p>
        </div>
        <button
          type="button"
          onClick={askLocation}
          disabled={near.kind === "asking"}
          className="gb-btn-secondary min-h-[2.75rem]"
        >
          {near.kind === "asking" ? "Locating…" : "Show bids near me"}
        </button>
      </div>

      {near.kind === "denied" ? (
        <p className="mt-4 rounded-card border border-amber-300 bg-amber-50 p-4 text-sm leading-6 text-amber-900">
          Location permission was declined, so no personalized list — the regional
          best bids below are the same fresh board, sorted by region instead.
        </p>
      ) : null}
      {near.kind === "unavailable" ? (
        <p className="mt-4 rounded-card border border-amber-300 bg-amber-50 p-4 text-sm leading-6 text-amber-900">
          Your location could not be determined, so no personalized list — the
          regional best bids below are the same fresh board, sorted by region
          instead.
        </p>
      ) : null}

      {nearList ? (
        <div className="gb-card mt-6 p-5">
          <h3 className="font-semibold text-field-900">Nearest regions to you</h3>
          <p className="mt-1 text-xs leading-5 text-ink/55">
            Distances are approximate, to each region&apos;s centre — your location
            stays on this device and is never sent or stored.
          </p>
          <div className="mt-3 grid gap-6" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 20rem), 1fr))" }}>
            {nearList.slice(0, 2).map((entry) => (
              <div key={entry.region.id}>
                <h4 className="text-sm font-semibold text-field-800">
                  {entry.region.label}{" "}
                  <span className="font-medium text-ink/55">
                    · ~{entry.approxKm.toLocaleString()} km
                  </span>
                </h4>
                <ul className="divide-y divide-black/5">
                  {entry.top.map((row, idx) => (
                    <BidLine key={row.id ?? `${entry.region.id}-${idx}`} row={row} />
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      ) : null}

    </section>
  );
}
