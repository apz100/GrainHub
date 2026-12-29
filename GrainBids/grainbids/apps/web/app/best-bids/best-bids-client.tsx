"use client";

import Link from "next/link";
import CompanyTown from "../_components/company-town";
import { useEffect, useMemo, useRef, useState } from "react";
import type { BidRow } from "../_components/bid-regions";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { distanceLabel, enrichRows, filterSearchRows, groupByDelivery, knownPlace, originCandidates, placeSuggestions, type OriginCandidate } from "./best-bids-search";
import {
  SAVED_LOCATIONS_KEY, WATCHLIST_KEY, isWatched, parseSavedLocations, parseWatchlist,
  removeSavedLocation, toggleWatchItem, upsertSavedLocation,
  type SavedLocation, type WatchItem,
} from "@/lib/saved-places";

const COMMODITIES = [
  { key: "corn", label: "Corn" },
  { key: "soybean", label: "Soybeans" },
  { key: "wheat", label: "Wheat" },
  { key: "oat", label: "Oats" },
  { key: "canola", label: "Canola" },
  { key: "barley", label: "Barley" },
];

type Origin = { lat: number; lng: number; label: string };

export default function BestBidsClient({ rows: initialRows, failed }: { rows: BidRow[]; failed: boolean }) {
  const [initialPlace] = useState(() => {
    if (typeof window === "undefined") return "";
    const params = new URLSearchParams(window.location.search);
    return params.get("place") ?? "";
  });
  const [rows, setRows] = useState<BidRow[]>(initialRows);
  const [place, setPlace] = useState(initialPlace);
  const [origin, setOrigin] = useState<Origin | null>(null);
  const [radiusKm, setRadiusKm] = useState(() => {
    if (typeof window === "undefined") return 100;
    const r = Number(new URLSearchParams(window.location.search).get("radius"));
    return Number.isFinite(r) && r >= 10 && r <= 500 ? r : 100;
  });
  const [unit, setUnit] = useState<"km" | "mi">("km");
  const [picked, setPicked] = useState<string[]>(["corn", "soybean", "wheat"]);
  const [month, setMonth] = useState("");
  const [sort, setSort] = useState<"cash" | "basis" | "distance" | "area" | "company">("cash");
  const [status, setStatus] = useState("");
  const [target, setTarget] = useState("");
  const [tab, setTab] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [expanded, setExpanded] = useState<string | null>(null);
  // Address/town confirm dropdown (Adam 2026-12-28): suggestions
  // appear as you type; tapping one confirms the origin, then
  // radius + results apply. No blind Search press required.
  const [suggestions, setSuggestions] = useState<OriginCandidate[]>([]);
  const [suggestOpen, setSuggestOpen] = useState(false);
  const [highlight, setHighlight] = useState(-1);
  const confirmedPlace = useRef("");
  // Saved locations + watchlist: browser-local only, never sent anywhere.
  const [savedLocations, setSavedLocations] = useState<SavedLocation[]>([]);
  const [watchlist, setWatchlist] = useState<WatchItem[]>([]);

  useEffect(() => {
    if (initialPlace) {
      const known = knownPlace(initialPlace);
      if (known) {
        confirmedPlace.current = initialPlace;
        setOrigin(known);
        setStatus(`Searching within ${radiusKm} km of ${known.label}.`);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    try {
      setSavedLocations(parseSavedLocations(window.localStorage.getItem(SAVED_LOCATIONS_KEY)));
      setWatchlist(parseWatchlist(window.localStorage.getItem(WATCHLIST_KEY)));
    } catch { /* storage unavailable */ }
  }, []);

  function persistLocations(next: SavedLocation[]) {
    setSavedLocations(next);
    try { window.localStorage.setItem(SAVED_LOCATIONS_KEY, JSON.stringify(next)); } catch { /* ignore */ }
  }
  function persistWatchlist(next: WatchItem[]) {
    setWatchlist(next);
    try { window.localStorage.setItem(WATCHLIST_KEY, JSON.stringify(next)); } catch { /* ignore */ }
  }
  function saveCurrentLocation() {
    if (!origin) { setStatus("Search a location first, then save it."); return; }
    const name = origin.label === "your location" ? "My location" : origin.label;
    persistLocations(upsertSavedLocation(savedLocations, {
      id: `${origin.lat.toFixed(4)},${origin.lng.toFixed(4)}`,
      name, lat: origin.lat, lng: origin.lng, label: origin.label,
      radiusKm, commodities: picked,
    }));
    setStatus(`Saved ${name} — it stays in this browser.`);
  }
  function applySavedLocation(saved: SavedLocation) {
    setOrigin({ lat: saved.lat, lng: saved.lng, label: saved.label });
    setRadiusKm(saved.radiusKm);
    if (saved.commodities.length) setPicked(saved.commodities);
    setPlace("");
    setStatus(`Searching within ${saved.radiusKm} km of ${saved.label}.`);
  }


  function confirmOrigin(c: OriginCandidate) {
    confirmedPlace.current = c.label;
    setOrigin({ lat: c.lat, lng: c.lng, label: c.label });
    setPlace(c.label);
    setSuggestions([]);
    setSuggestOpen(false);
    setHighlight(-1);
    const radius = unit === "km" ? `${radiusKm} km` : `${Math.round(radiusKm / 1.609344)} miles`;
    setStatus(`Confirmed ${c.label} — searching within ${radius}.`);
  }

  // Live suggestions: mapped towns instantly, geocoder addresses
  // debounced. Skipped right after a tap-confirm fills the box.
  useEffect(() => {
    const q = place.trim();
    if (q.length < 2 || q === confirmedPlace.current) {
      setSuggestions([]);
      setSuggestOpen(false);
      return;
    }
    const local = placeSuggestions(q);
    setSuggestions(local);
    setSuggestOpen(true);
    setHighlight(-1);
    if (q.length < 3) return;
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      fetch(
        `https://nominatim.openstreetmap.org/search?format=json&limit=5&addressdetails=1&countrycodes=ca,us&q=${encodeURIComponent(q)}`,
        { headers: { Accept: "application/json" }, signal: ctrl.signal }
      )
        .then((res) => (res.ok ? res.json() : []))
        .then((hits: Array<{ lat: string; lon: string; display_name: string }>) => {
          const remote = originCandidates(hits, q).map((c) => ({ ...c, detail: "Address / place — tap to confirm" }));
          const merged = [...local];
          for (const c of remote) {
            const dup = merged.some(
              (m) => Math.abs(m.lat - c.lat) < 0.05 && Math.abs(m.lng - c.lng) < 0.05
            );
            if (!dup) merged.push(c);
          }
          setSuggestions(merged.slice(0, 6));
          setSuggestOpen(true);
        })
        .catch(() => { /* local suggestions still stand */ });
    }, 350);
    return () => { clearTimeout(timer); ctrl.abort(); };
  }, [place]);

  // Radius search is server-side on resolved location coordinates
  // (not the top-200 preview pool, which starved regions like
  // Ottawa). Falls back to the initial pool if the call fails.
  useEffect(() => {
    if (!origin) { setRows(initialRows); return; }
    let cancelled = false;
    const params = new URLSearchParams({
      lat: String(origin.lat), lng: String(origin.lng),
      radius_km: String(radiusKm), limit: "1000",
    });
    fetch(`${API_BASE}/api/normalized-prices/search?${params}`, { headers: buildApiHeaders() })
      .then((res) => (res.ok ? res.json() : null))
      .then((payload: { rows?: BidRow[] } | null) => {
        if (!cancelled && payload?.rows) {
          // Server radius search only sees locations with stored
          // coordinates; if it returns nothing, fall back to the
          // preview pool so town-centre coords can still match
          // nearby bids (e.g. Simcoe -> Delhi) instead of blank.
          setRows(payload.rows.length ? payload.rows : initialRows);
          if (!payload.rows.length) {
            setStatus(`No mapped bids within ${radiusKm} km of ${origin.label} yet — showing the closest board bids we can place. Widen the radius or try a nearby town.`);
          }
        }
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [origin, radiusKm, initialRows]);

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
      confirmOrigin(known);
      return;
    }
    setStatus("Looking up that location…");
    try {
      const res = await fetch(
        `https://nominatim.openstreetmap.org/search?format=json&limit=5&addressdetails=1&countrycodes=ca,us&q=${encodeURIComponent(q)}`,
        { headers: { Accept: "application/json" } }
      );
      const hits = (await res.json()) as Array<{ lat: string; lon: string; display_name: string }>;
      const choices = originCandidates(hits, q);
      if (!choices.length) {
        setStatus("Could not find that address. Try a street address, “London, ON”, or a postal/ZIP code.");
        return;
      }
      if (choices.length > 1) {
        // Same-name towns: the user picks from the dropdown.
        // Never guess their origin.
        setSuggestions(choices.map((c) => ({ ...c, detail: "Tap to confirm" })));
        setSuggestOpen(true);
        setStatus("More than one place matches — tap yours:");
        return;
      }
      confirmOrigin(choices[0]);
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
        setStatus("Could not set alert — sign in, then try again.");
        return;
      }
      if (!res.ok) throw new Error(String(res.status));
      setStatus(`Alert set: cash price at or above $${Number(target).toFixed(2)}/bu.`);
    } catch {
      setStatus("Could not set alert — sign in, then try again.");
    }
  }

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">Search bids</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight text-field-900 sm:text-4xl">
        Best bids near you
      </h1>
      <p className="mt-2 max-w-3xl text-sm text-field-900/65">
        Enter your location, choose your grains, and set how far you will haul. Bids are
        grouped by delivery month, Company – Town on every row, cash price and basis
        labelled CAD or USD and never converted.
      </p>

      <section className="mt-6 rounded-card border border-field-900/10 bg-cream/90 p-4 shadow-card sm:p-5">
        <div className="grid gap-4 md:grid-cols-[1fr_auto]">
          <div
            className="relative block"
            onBlur={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget as Node)) setSuggestOpen(false);
            }}
          >
            <label htmlFor="best-bids-place" className="text-sm font-semibold text-field-900">
              Your address, town, or postal / ZIP code
            </label>
            <div className="relative">
            <input
              id="best-bids-place"
              value={place}
              autoComplete="off"
              role="combobox"
              aria-expanded={suggestOpen && suggestions.length > 0}
              aria-controls="best-bids-place-listbox"
              aria-activedescendant={highlight >= 0 ? `best-bids-place-${highlight}` : undefined}
              onChange={(e) => { confirmedPlace.current = ""; setPlace(e.target.value); }}
              onFocus={() => { if (suggestions.length) setSuggestOpen(true); }}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown" && suggestions.length) {
                  e.preventDefault();
                  setSuggestOpen(true);
                  setHighlight((h) => Math.min(h + 1, suggestions.length - 1));
                } else if (e.key === "ArrowUp" && suggestions.length) {
                  e.preventDefault();
                  setHighlight((h) => Math.max(h - 1, 0));
                } else if (e.key === "Enter") {
                  e.preventDefault();
                  if (suggestOpen && highlight >= 0 && suggestions[highlight]) confirmOrigin(suggestions[highlight]);
                  else resolvePlace();
                } else if (e.key === "Escape") {
                  setSuggestOpen(false);
                }
              }}
              placeholder="Start typing — Simcoe, London, ON · 47901"
              className="mt-1 w-full rounded-lg border border-field-900/20 bg-cream px-3 py-2.5 text-base sm:text-sm"
            />
            {suggestOpen && suggestions.length > 0 ? (
              <ul
                id="best-bids-place-listbox"
                role="listbox"
                aria-label="Confirm your address or town"
                className="absolute inset-x-0 top-full z-30 mt-1 overflow-hidden rounded-lg border border-field-900/20 bg-cream shadow-card"
              >
                {suggestions.map((c, i) => (
                  <li key={`${c.lat},${c.lng},${c.label}`} role="option" aria-selected={i === highlight} id={`best-bids-place-${i}`}>
                    <button
                      type="button"
                      onClick={() => confirmOrigin(c)}
                      onMouseEnter={() => setHighlight(i)}
                      className={`block min-h-[2.75rem] w-full px-3 py-2.5 text-left ${i === highlight ? "bg-field-50" : "bg-cream"}`}
                    >
                      <span className="block text-sm font-semibold text-field-900">📍 {c.label}</span>
                      {c.detail ? <span className="block text-xs text-field-900/55">{c.detail}</span> : null}
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
            </div>
            <span className="mt-1 block text-xs text-field-900/55">
              Pick your town or address from the list to confirm it, then set your haul radius below.
            </span>
          </div>
          <div className="grid grid-cols-[auto_1fr] items-end gap-2 md:flex">
            <button onClick={resolvePlace} className="gb-btn-primary whitespace-nowrap px-4 sm:px-6">Search</button>
            <button onClick={useMyLocation} className="gb-btn-secondary whitespace-nowrap px-4 sm:px-6">Use my location</button>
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
            <span className="mt-2 flex flex-wrap gap-2">
              {[25, 50, 100, 200].map((r) => (
                <button key={r} type="button" onClick={() => setRadiusKm(r)} aria-pressed={radiusKm === r}
                  className={`min-h-[2.75rem] rounded-full px-4 py-2 text-sm font-semibold ${radiusKm === r ? "bg-field-700 text-cream" : "border border-field-900/20 bg-cream text-field-900/70"}`}>
                  {unit === "km" ? `${r} km` : `${Math.round(r / 1.609344)} mi`}
                </button>
              ))}
            </span>
            <span className="mt-2 flex gap-2 text-xs">
              {(["km", "mi"] as const).map((u) => (
                <button key={u} onClick={() => setUnit(u)}
                  className={`rounded-full px-2.5 py-1 font-semibold ${unit === u ? "bg-field-700 text-cream" : "bg-cream text-field-900/60"}`}>
                  {u === "km" ? "Kilometres" : "Miles"}
                </button>
              ))}
            </span>
          </label>
          <label className="block">
            <span className="text-sm font-semibold text-field-900">Delivery month</span>
            <select value={month} onChange={(e) => setMonth(e.target.value)}
              className="mt-1 w-full rounded-lg border border-field-900/20 bg-cream px-3 py-2.5 text-base sm:text-sm">
              <option value="">All delivery months, grouped</option>
              {months.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="text-sm font-semibold text-field-900">Sort by</span>
            <select value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}
              className="mt-1 w-full rounded-lg border border-field-900/20 bg-cream px-3 py-2.5 text-base sm:text-sm">
              <option value="cash">Highest cash price</option>
              <option value="basis">Highest basis</option>
              <option value="distance">Nearest first</option>
              <option value="area">Area</option>
              <option value="company">Company</option>
            </select>
          </label>
        </div>

        <div className="mt-5 flex flex-wrap gap-2" aria-label="Grains">
          {COMMODITIES.map((c) => {
            const on = picked.includes(c.key);
            return (
              <button key={c.key} aria-pressed={on}
                onClick={() => setPicked(on ? picked.filter((k) => k !== c.key) : [...picked, c.key])}
                className={`rounded-full px-4 py-2 text-sm font-semibold ${on ? "bg-field-700 text-cream" : "border border-field-900/20 bg-cream text-field-900/65"}`}>
                {c.label}
              </button>
            );
          })}
        </div>

        <div className="mt-5 flex flex-wrap items-end gap-2 border-t border-field-900/10 pt-4">
          <label className="block">
            <span className="text-sm font-semibold text-field-900">Target cash price ($/bu)</span>
            <input value={target} onChange={(e) => setTarget(e.target.value)} inputMode="decimal"
              placeholder="6.75" className="mt-1 w-32 rounded-lg border border-field-900/20 bg-cream px-3 py-2 text-base sm:text-sm" />
          </label>
          <button onClick={saveSearch} className="gb-btn-secondary flex-1 whitespace-nowrap px-4 sm:flex-none sm:px-6">Save search</button>
          <button onClick={createAlert} className="gb-btn-secondary flex-1 whitespace-nowrap px-4 sm:flex-none sm:px-6">Alert me at target</button>
          <Link href="/watchlists" className="text-sm font-semibold text-field-700 hover:underline">Watchlists</Link>
          <Link href="/alerts" className="text-sm font-semibold text-field-700 hover:underline">Alerts</Link>
        </div>
        {status ? <p className="mt-3 text-sm text-field-900" role="status">{status}</p> : null}
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-field-900/10 pt-4">
          <span className="text-sm font-semibold text-field-900">Saved locations</span>
          {savedLocations.map((saved) => (
            <span key={saved.id} className="inline-flex items-center gap-1 rounded-full border border-field-900/20 bg-cream py-1 pl-3 pr-1.5 text-sm font-semibold text-field-900">
              <button onClick={() => applySavedLocation(saved)}>{saved.name} · {saved.radiusKm} km</button>
              <button aria-label={`Remove saved location ${saved.name}`}
                onClick={() => persistLocations(removeSavedLocation(savedLocations, saved.id))}
                className="rounded-full px-1.5 text-field-900/45 hover:text-field-900">×</button>
            </span>
          ))}
          <button onClick={saveCurrentLocation} disabled={!origin}
            className="gb-btn-secondary whitespace-nowrap px-4 disabled:opacity-50">Save this location</button>
          <span className="text-xs text-field-900/50">Saved in this browser only.</span>
        </div>
      </section>

      {watchlist.length > 0 ? (
        <section className="mt-6 rounded-card border border-field-900/10 bg-cream p-4 shadow-card sm:p-5" aria-label="Your watchlist">
          <h2 className="font-serif text-xl tracking-tight text-field-900">Your watchlist</h2>
          <ul className="mt-3 divide-y divide-field-900/5">
            {watchlist.map((item) => {
              const match = enriched
                .filter((r) => r.label === item.label && (r.commodity_name ?? r.commodity ?? "").toLowerCase() === item.commodity.toLowerCase() && r.cash_price_bu != null)
                .sort((a, b) => (b.cash_price_bu ?? 0) - (a.cash_price_bu ?? 0))[0];
              return (
                <li key={item.key} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                  <span className="min-w-0">
                    <CompanyTown label={item.label} />
                    <span className="block text-xs text-field-900/55">{item.commodity}{match ? ` · ${match.deliveryGroup}` : " · not on the current board"}</span>
                  </span>
                  <span className="flex items-center gap-3">
                    {match ? (
                      <span className="font-bold tabular-nums text-field-900">
                        ${match.cash_price_bu?.toFixed(2)}/bu {match.currencyLabel ?? ""}
                        <span className="block text-right text-xs font-semibold text-field-900/55">
                          {match.basis == null ? "Basis —" : `${match.basis >= 0 ? "+" : ""}${match.basis.toFixed(2)} basis`}
                        </span>
                      </span>
                    ) : null}
                    <button aria-label={`Remove ${item.label} ${item.commodity} from watchlist`}
                      onClick={() => persistWatchlist(toggleWatchItem(watchlist, item.label, item.commodity))}
                      className="rounded-full px-1.5 text-field-900/45 hover:text-field-900">×</button>
                  </span>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}

      {failed ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5 text-sm text-field-900">
          Could not load bids — the API may be waking up. <Link className="font-semibold underline" href="/best-bids">Retry</Link>
        </section>
      ) : (
        <>
          <div className="mt-8 flex flex-wrap items-end justify-between gap-2">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">Results</p>
              <h2 className="mt-1 break-words font-serif text-2xl tracking-tight text-field-900">
                Top bids{origin ? ` within ${radiusDisplay} of ${origin.label}` : " on today's board"}
              </h2>
            </div>
            <p className="shrink-0 text-sm text-field-900/55">{visible.length} bids · tap a bid for details</p>
          </div>
          {origin && unknownDistance > 0 ? (
            <p className="mt-2 text-sm text-field-900/55">{unknownDistance} bids hidden — no mapped town coordinates yet.</p>
          ) : null}
          {groups.length === 0 ? (
            <section className="gb-card mt-5 p-6 text-sm text-field-900/70">No bids match. Widen the radius, add a grain, or clear the delivery month.</section>
          ) : (() => {
            const active = groups.find((g) => g.month === tab) ?? groups[0];
            const shown = showAll ? active.rows : active.rows.slice(0, 10);
            return (
              <section className="mt-5 overflow-hidden rounded-card border border-field-900/10 bg-cream shadow-card">
                <div className="flex snap-x gap-2 overflow-x-auto bg-field-900 px-4 py-3 [-webkit-overflow-scrolling:touch] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden sm:px-6" role="tablist" aria-label="Delivery month">
                  {groups.map((g) => (
                    <button key={g.month} role="tab" aria-selected={g.month === active.month}
                      onClick={() => { setTab(g.month); setShowAll(false); setExpanded(null); }}
                      className={`shrink-0 snap-start whitespace-nowrap rounded-full px-4 py-2 text-sm font-semibold ${g.month === active.month ? "bg-wheat text-field-900" : "bg-cream/10 text-cream hover:bg-cream/20"}`}>
                      {g.month}
                    </button>
                  ))}
                </div>
                <ul className="divide-y divide-field-900/5">
                  {shown.map((r, i) => {
                    const key = String(r.id ?? `${r.label}-${i}`);
                    const open = expanded === key;
                    return (
                      <li key={key} className={i === 0 ? "bg-field-50" : "bg-cream"}>
                        <button onClick={() => setExpanded(open ? null : key)} aria-expanded={open}
                          className="grid w-full grid-cols-[2rem_minmax(0,1fr)_auto] items-center gap-2.5 px-3.5 py-4 text-left sm:gap-4 sm:px-6">
                          <span aria-hidden className={`flex h-8 w-8 items-center justify-center rounded-full text-xs font-bold tabular-nums ${i === 0 ? "bg-wheat text-field-900" : "bg-field-50 text-field-700"}`}>{i + 1}</span>
                          <span className="min-w-0">
                            <CompanyTown label={r.label} className="text-base" />
                            <span className="mt-0.5 block break-words text-xs text-field-900/55 sm:text-sm">
                              {r.commodity_name ?? r.commodity}
                              {distanceLabel(r) ? ` · ${distanceLabel(r)}` : ""}
                            </span>
                          </span>
                          <span className="shrink-0 text-right">
                            <span className="block whitespace-nowrap text-base font-bold tabular-nums leading-tight text-field-900 sm:text-xl">
                              ${r.cash_price_bu?.toFixed(2)}<span className="text-xs font-semibold text-field-900/55 sm:text-sm">/bu {r.currencyLabel ?? ""}</span>
                            </span>
                            <span className={`mt-0.5 block text-sm font-semibold tabular-nums ${r.basis != null && r.basis >= 0 ? "text-field-700" : "text-field-900/55"}`}>
                              {r.basis == null ? "Basis —" : `${r.basis >= 0 ? "+" : ""}${r.basis.toFixed(2)} basis`}
                            </span>
                          </span>
                        </button>
                        {open ? (
                          <div className="grid gap-2 border-t border-field-900/5 bg-field-50/60 px-4 py-4 text-sm text-field-900/70 sm:grid-cols-3 sm:px-6">
                            <p><span className="font-semibold text-field-900">Delivery</span><br />{active.month}</p>
                            <p><span className="font-semibold text-field-900">Futures</span><br />{r.futures_month ?? "—"}</p>
                            <p><span className="font-semibold text-field-900">Captured</span><br />{r.captured_at ? new Date(r.captured_at).toLocaleDateString("en-CA", { month: "short", day: "numeric", year: "numeric" }) : "—"}</p>
                            {r.coordinate_precision === "exact" && r.street_address ? (
                            <p className="sm:col-span-3"><span className="font-semibold text-field-900">Facility</span><br />{r.street_address}{r.city ? `, ${r.city}` : ""}</p>
                          ) : null}
                          <p className="sm:col-span-3">
                            <button
                              aria-pressed={isWatched(watchlist, r.label, r.commodity_name ?? r.commodity ?? "")}
                              onClick={() => persistWatchlist(toggleWatchItem(watchlist, r.label, r.commodity_name ?? r.commodity ?? ""))}
                              className="gb-btn-secondary px-4">
                              {isWatched(watchlist, r.label, r.commodity_name ?? r.commodity ?? "") ? "★ Watching" : "☆ Watch this bid"}
                            </button>
                          </p>
                          <p className="sm:col-span-3">Confirm the bid with the buyer before hauling.</p>
                          </div>
                        ) : null}
                      </li>
                    );
                  })}
                </ul>
                {active.rows.length > 10 ? (
                  <button onClick={() => setShowAll(!showAll)} className="w-full border-t border-field-900/5 bg-cream px-6 py-4 text-sm font-semibold text-field-700 hover:bg-field-50">
                    {showAll ? "Show top 10" : `Show all ${active.rows.length} bids for ${active.month}`}
                  </button>
                ) : null}
              </section>
            );
          })()}
        </>
      )}
      <p className="mt-6 text-xs text-field-900/50">
        Distance is town-centre to town-centre for delivery points we have mapped; confirm
        the bid with the buyer before hauling.
      </p>
    </main>
  );
}
