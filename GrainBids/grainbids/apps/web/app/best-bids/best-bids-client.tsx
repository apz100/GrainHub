"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import type { BidRow } from "../_components/bid-regions";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { enrichRows, filterSearchRows, groupByDelivery, knownPlace } from "./best-bids-search";

const COMMODITIES = [
  { key: "corn", label: "Corn" },
  { key: "soybean", label: "Soybeans" },
  { key: "wheat", label: "Wheat" },
  { key: "oat", label: "Oats" },
  { key: "canola", label: "Canola" },
  { key: "barley", label: "Barley" },
];

type Origin = { lat: number; lng: number; label: string };

export default function BestBidsClient({ rows, failed }: { rows: BidRow[]; failed: boolean }) {
  const [place, setPlace] = useState("");
  const [origin, setOrigin] = useState<Origin | null>(null);
  const [radiusKm, setRadiusKm] = useState(100);
  const [unit, setUnit] = useState<"km" | "mi">("km");
  const [picked, setPicked] = useState<string[]>(["corn", "soybean", "wheat"]);
  const [month, setMonth] = useState("");
  const [sort, setSort] = useState<"cash" | "basis" | "distance">("cash");
  const [status, setStatus] = useState("");
  const [target, setTarget] = useState("");

  const enriched = useMemo(() => enrichRows(rows, origin), [rows, origin]);
  const months = useMemo(
    () => [...new Set(enriched.map((r) => r.deliveryGroup))].sort(),
    [enriched]
  );
  const { rows: visible, unknownDistance } = useMemo(
    () =>
      filterSearchRows(enriched, {
        commodities: picked,
        radiusKm,
        hasOrigin: origin != null,
        deliveryMonth: month,
        sort,
      }),
    [enriched, picked, radiusKm, origin, month, sort]
  );
  const groups = useMemo(() => groupByDelivery(visible, 30), [visible]);
  const radiusDisplay = unit === "km" ? `${radiusKm} km` : `${Math.round(radiusKm / 1.609344)} miles`;

  async function resolvePlace() {
    const q = place.trim();
    if (!q) return;
    const known = knownPlace(q);
    if (known) {
      setOrigin(known);
      setStatus(`Searching within ${radiusDisplay} of ${known.label}.`);
      return;
    }
    setStatus("Looking up that location…");
    try {
      const res = await fetch(
        `https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=ca,us&q=${encodeURIComponent(q)}`,
        { headers: { Accept: "application/json" } }
      );
      const hits = (await res.json()) as Array<{ lat: string; lon: string; display_name: string }>;
      if (!hits.length) {
        setStatus("Could not find that town or postal code. Try “London, ON” or a postal/ZIP code.");
        return;
      }
      setOrigin({ lat: Number(hits[0].lat), lng: Number(hits[0].lon), label: hits[0].display_name.split(",").slice(0, 2).join(",") });
      setStatus(`Searching within ${radiusDisplay} of ${q}.`);
    } catch {
      setStatus("Location lookup failed. Use “Use my location” or a town we cover, like London or Lafayette.");
    }
  }

  function useMyLocation() {
    if (!navigator.geolocation) {
      setStatus("This browser does not share location.");
      return;
    }
    setStatus("Getting your location… it stays in your browser.");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setOrigin({ lat: pos.coords.latitude, lng: pos.coords.longitude, label: "your location" });
        setPlace("");
        setStatus(`Searching within ${radiusDisplay} of your location.`);
      },
      () => setStatus("Location permission denied. Enter a town or postal code instead."),
      { timeout: 10000 }
    );
  }

  async function saveSearch() {
    const headers = buildApiHeaders();
    const name = `${picked.map((k) => COMMODITIES.find((c) => c.key === k)?.label ?? k).join(", ")} near ${origin?.label ?? place ?? "board"} (${radiusDisplay})`;
    try {
      for (const key of picked) {
        const label = COMMODITIES.find((c) => c.key === key)?.label ?? key;
        const params = new URLSearchParams({ name: `${label} — ${name}`.slice(0, 200), commodity_name: label });
        if (place.trim()) params.set("location", place.trim());
        if (month) params.set("delivery_months", month);
        if (target && Number.isFinite(Number(target))) params.set("target_cash_price_bu", target);
        const res = await fetch(`${API_BASE}/api/saved-searches?${params}`, { method: "POST", headers });
        if (res.status === 402) {
          setStatus("Saved searches are part of BidsPro. See Pricing to upgrade.");
          return;
        }
        if (!res.ok) throw new Error(String(res.status));
      }
      setStatus("Search saved to your watchlist.");
    } catch {
      setStatus("Could not save — sign in with a BidsPro account, then try again.");
    }
  }

  async function createAlert() {
    if (!target || !Number.isFinite(Number(target))) {
      setStatus("Enter a target cash price first, e.g. 6.75.");
      return;
    }
    const params = new URLSearchParams({
      rule_type: "cash_price_bu",
      threshold_value: target,
      comparison_operator: ">=",
    });
    if (place.trim()) params.set("location", place.trim());
    if (month) params.set("delivery_months", month);
    try {
      const res = await fetch(`${API_BASE}/api/alerts/rules?${params}`, {
        method: "POST",
        headers: buildApiHeaders(),
      });
      if (res.status === 402) {
        setStatus("Price alerts are part of BidsPro. See Pricing to upgrade.");
        return;
      }
      if (!res.ok) throw new Error(String(res.status));
      setStatus(`Alert set: cash price at or above $${Number(target).toFixed(2)}/bu.`);
    } catch {
      setStatus("Could not set alert — sign in with a BidsPro account, then try again.");
    }
  }

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">Search bids</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight text-field-900 sm:text-4xl">
        Best bids near you
      </h1>
      <p className="mt-2 max-w-3xl text-sm text-black/65">
        Enter your location, choose your grains, and set how far you will haul. Bids are
        grouped by delivery month, Company – Town on every row, cash price and basis
        labelled CAD or USD and never converted.
      </p>

      <section className="mt-6 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card">
        <div className="grid gap-4 md:grid-cols-[1fr_auto]">
          <label className="block">
            <span className="text-sm font-semibold text-field-900">Location or postal / ZIP code</span>
            <input
              value={place}
              onChange={(e) => setPlace(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && resolvePlace()}
              placeholder="London, ON · N6A 1A1 · Lafayette, IN · 47901"
              className="mt-1 w-full rounded-lg border border-black/20 bg-white px-3 py-2.5 text-sm"
            />
          </label>
          <div className="flex items-end gap-2">
            <button onClick={resolvePlace} className="gb-btn-primary">Search</button>
            <button onClick={useMyLocation} className="gb-btn-secondary">Use my location</button>
          </div>
        </div>

        <div className="mt-5 grid gap-5 md:grid-cols-3">
          <label className="block">
            <span className="flex justify-between text-sm font-semibold text-field-900">
              Haul radius <span>{radiusDisplay}</span>
            </span>
            <input
              type="range" min={10} max={500} step={10} value={radiusKm}
              onChange={(e) => setRadiusKm(Number(e.target.value))}
              className="mt-2 w-full accent-field-700"
              aria-label="Haul radius"
            />
            <span className="mt-1 flex gap-2 text-xs">
              {(["km", "mi"] as const).map((u) => (
                <button key={u} onClick={() => setUnit(u)}
                  className={`rounded-full px-2.5 py-1 font-semibold ${unit === u ? "bg-field-700 text-white" : "bg-white text-black/60"}`}>
                  {u === "km" ? "Kilometres" : "Miles"}
                </button>
              ))}
            </span>
          </label>
          <label className="block">
            <span className="text-sm font-semibold text-field-900">Delivery month</span>
            <select value={month} onChange={(e) => setMonth(e.target.value)}
              className="mt-1 w-full rounded-lg border border-black/20 bg-white px-3 py-2.5 text-sm">
              <option value="">All delivery months, grouped</option>
              {months.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="text-sm font-semibold text-field-900">Sort by</span>
            <select value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}
              className="mt-1 w-full rounded-lg border border-black/20 bg-white px-3 py-2.5 text-sm">
              <option value="cash">Highest cash price</option>
              <option value="basis">Highest basis</option>
              <option value="distance">Nearest first</option>
            </select>
          </label>
        </div>

        <div className="mt-5 flex flex-wrap gap-2" aria-label="Grains">
          {COMMODITIES.map((c) => {
            const on = picked.includes(c.key);
            return (
              <button key={c.key} aria-pressed={on}
                onClick={() => setPicked(on ? picked.filter((k) => k !== c.key) : [...picked, c.key])}
                className={`rounded-full px-4 py-2 text-sm font-semibold ${on ? "bg-field-700 text-white" : "border border-black/20 bg-white text-black/65"}`}>
                {c.label}
              </button>
            );
          })}
        </div>

        <div className="mt-5 flex flex-wrap items-end gap-2 border-t border-black/10 pt-4">
          <label className="block">
            <span className="text-sm font-semibold text-field-900">Target cash price ($/bu)</span>
            <input value={target} onChange={(e) => setTarget(e.target.value)} inputMode="decimal"
              placeholder="6.75" className="mt-1 w-32 rounded-lg border border-black/20 bg-white px-3 py-2 text-sm" />
          </label>
          <button onClick={saveSearch} className="gb-btn-secondary">Save search</button>
          <button onClick={createAlert} className="gb-btn-secondary">Alert me at target</button>
          <Link href="/watchlists" className="text-sm font-semibold text-field-700 hover:underline">Watchlists</Link>
          <Link href="/alerts" className="text-sm font-semibold text-field-700 hover:underline">Alerts</Link>
        </div>
        {status ? <p className="mt-3 text-sm text-field-900" role="status">{status}</p> : null}
      </section>

      {failed ? (
        <section className="mt-8 rounded-lg border border-amber-300 bg-amber-50 p-5 text-sm text-amber-900">
          Could not load bids — the API may be waking up. <Link className="font-semibold underline" href="/best-bids">Retry</Link>
        </section>
      ) : (
        <>
          <p className="mt-6 text-sm text-black/60">
            {visible.length} bids{origin ? ` within ${radiusDisplay} of ${origin.label}` : " on today's board"}
            {origin && unknownDistance > 0
              ? ` · ${unknownDistance} bids hidden because their delivery point has no mapped town coordinates yet`
              : ""}
            . Top 30 per delivery month.
          </p>
          {groups.length === 0 ? (
            <section className="mt-4 rounded-card border border-black/10 bg-cream/90 p-5 text-sm">
              No bids match. Widen the radius, add a grain, or clear the delivery month.
            </section>
          ) : groups.map((group) => (
            <section key={group.month} className="mt-6 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card">
              <h2 className="font-serif text-xl text-field-900">{group.month} delivery</h2>
              <ul className="mt-3 divide-y divide-black/5">
                {group.rows.map((r, i) => (
                  <li key={r.id ?? `${r.label}-${i}`} className="flex flex-wrap items-baseline justify-between gap-2 py-3">
                    <div>
                      <p className="font-semibold text-field-900">{r.label}</p>
                      <p className="text-sm text-black/60">
                        {r.commodity_name ?? r.commodity}
                        {r.distanceKm != null ? ` · ${Math.round(r.distanceKm)} km away` : ""}
                        {r.futures_month ? ` | Futures: ${r.futures_month}` : ""}
                        {r.captured_at ? ` · ${new Date(r.captured_at).toLocaleDateString("en-CA", { month: "short", day: "numeric" })}` : ""}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-lg font-bold tabular-nums text-field-900">
                        ${r.cash_price_bu?.toFixed(2)}/bu {r.currencyLabel ?? ""}
                      </p>
                      <p className="text-sm tabular-nums text-black/60">
                        {r.basis == null ? "Basis —" : `${r.basis >= 0 ? "+" : ""}${r.basis.toFixed(2)} basis`}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </>
      )}
      <p className="mt-6 text-xs text-black/50">
        Distance is town-centre to town-centre for delivery points we have mapped; confirm
        the bid with the buyer before hauling.
      </p>
    </main>
  );
}
