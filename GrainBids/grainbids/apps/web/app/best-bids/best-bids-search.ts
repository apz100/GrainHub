import {
  buyerLocationLabel,
  buyerName,
  commodityKey,
  displayCurrency,
  haversineKm,
  LOCAL_AREAS,
  monthYearLabel,
  regionForRow,
  type BidRow,
} from "../_components/bid-regions";

export type SearchRow = BidRow & {
  label: string;
  town: string | null;
  distanceKm: number | null;
  deliveryGroup: string;
  currencyLabel: string | null;
};

const TOWN_COORDS = new Map<string, { town: string; lat: number; lng: number }>();
for (const area of LOCAL_AREAS) {
  for (const t of area.towns) {
    for (const board of t.boardLocations) {
      TOWN_COORDS.set(board.trim().toLowerCase(), t);
    }
    TOWN_COORDS.set(t.town.trim().toLowerCase(), t);
  }
}


// Extra proven board towns for radius search only (not homepage
// local cards). Town-centre coordinates.
const EXTRA_TOWNS = [
  { town: "Windsor", lat: 42.3149, lng: -83.0364 },
  { town: "Chatham", lat: 42.4048, lng: -82.191 },
  { town: "Hamilton", lat: 43.2557, lng: -79.8711 },
  { town: "Prescott", lat: 44.709, lng: -75.517 },
  { town: "Johnstown", lat: 44.755, lng: -75.47 },
  { town: "Winchester", lat: 45.083, lng: -75.35 },
  { town: "Embrun", lat: 45.272, lng: -75.278 },
  { town: "Lucknow", lat: 43.953, lng: -81.51 },
  { town: "Collingwood", lat: 44.5, lng: -80.217 },
  { town: "Simcoe", lat: 42.837, lng: -80.303 },
  { town: "Delhi", lat: 42.85, lng: -80.5 },
  { town: "Tillsonburg", lat: 42.859, lng: -80.728 },
  { town: "Waterford", lat: 42.931, lng: -80.289 },
  { town: "Beeton", lat: 44.075, lng: -79.783 },
  { town: "Des Moines", lat: 41.5868, lng: -93.625 },
  { town: "Cedar Rapids", lat: 41.9779, lng: -91.6656 },
  { town: "Evansville", lat: 42.779, lng: -89.298 },
  { town: "Chilton", lat: 44.03, lng: -88.161 },
  { town: "Shell Rock", lat: 42.714, lng: -92.582 },
  { town: "Klemme", lat: 43.001, lng: -93.614 },
  { town: "Elgin", lat: 42.984, lng: -91.632 },
];
for (const t of EXTRA_TOWNS) TOWN_COORDS.set(t.town.toLowerCase(), t);

export function townCoordsForRow(row: BidRow) {
  // Server-resolved coordinates first (locations table); the
  // hardcoded town map is only a fallback for ungeocoded rows.
  if (row.latitude != null && row.longitude != null) {
    return { town: row.town ?? row.location ?? "", lat: row.latitude, lng: row.longitude };
  }
  const loc = (row.location ?? "").trim().toLowerCase();
  if (TOWN_COORDS.has(loc)) return TOWN_COORDS.get(loc)!;
  const label = buyerLocationLabel(row);
  // Labels carry "Town, ST" since 2026-12-27; the coords map is
  // keyed by bare town, so strip the state/province suffix.
  const town = label.includes(" · ")
    ? label.split(" · ").pop()!.trim().toLowerCase().replace(/,\s*[a-z]{2}$/, "")
    : "";
  return TOWN_COORDS.get(town) ?? null;
}

/** Honest distance label: exact facility vs town-centre fallback. */
export function distanceLabel(row: SearchRow): string | null {
  if (row.distanceKm == null) return null;
  const km = Math.round(row.distanceKm);
  return row.coordinate_precision === "exact"
    ? `${km} km away`
    : `~${km} km away (town centre)`;
}

export function enrichRows(
  rows: BidRow[],
  origin: { lat: number; lng: number } | null
): SearchRow[] {
  return rows
    .filter((r) => r.cash_price_bu != null && buyerLocationLabel(r).includes(" · "))
    .map((row) => {
      const coords = townCoordsForRow(row);
      return {
        ...row,
        label: buyerLocationLabel(row).replace(" · ", " – "),
        town: coords?.town ?? null,
        distanceKm: row.distance_km ?? (origin && coords ? haversineKm(origin, coords) : null),
        deliveryGroup:
          monthYearLabel(row.delivery_label ?? row.delivery_month) ?? "Delivery month on board",
        currencyLabel: displayCurrency(row),
      };
    });
}

export function filterSearchRows(
  rows: SearchRow[],
  opts: {
    commodities: string[];
    radiusKm: number;
    hasOrigin: boolean;
    deliveryMonth: string;
    sort: "cash" | "basis" | "distance" | "area" | "company";
  }
): { rows: SearchRow[]; unknownDistance: number } {
  let unknownDistance = 0;
  const kept = rows.filter((r) => {
    if (opts.commodities.length && !opts.commodities.includes(commodityKey(r))) return false;
    if (opts.deliveryMonth && r.deliveryGroup !== opts.deliveryMonth) return false;
    if (opts.hasOrigin) {
      if (r.distanceKm == null) {
        unknownDistance += 1;
        return false;
      }
      if (r.distanceKm > opts.radiusKm) return false;
    }
    return true;
  });
  const by = {
    cash: (a: SearchRow, b: SearchRow) => (b.cash_price_bu ?? 0) - (a.cash_price_bu ?? 0),
    basis: (a: SearchRow, b: SearchRow) => (b.basis ?? -999) - (a.basis ?? -999),
    distance: (a: SearchRow, b: SearchRow) =>
      (a.distanceKm ?? 1e9) - (b.distanceKm ?? 1e9) ||
      (b.cash_price_bu ?? 0) - (a.cash_price_bu ?? 0),
    // Adam 2026-12-28: Area and Company are separate sort options,
    // not nested within each other. Area = bid region A–Z (rows
    // with no region last); Company = company A–Z. Town label is
    // only the stable tiebreak.
    area: (a: SearchRow, b: SearchRow) =>
      (regionForRow(a)?.label ?? "￿").localeCompare(regionForRow(b)?.label ?? "￿") ||
      a.label.localeCompare(b.label),
    company: (a: SearchRow, b: SearchRow) =>
      (buyerName(a) ?? a.label).localeCompare(buyerName(b) ?? b.label) ||
      a.label.localeCompare(b.label),
  }[opts.sort];
  return { rows: [...kept].sort(by), unknownDistance };
}

export function groupByDelivery(rows: SearchRow[], perGroup = 30) {
  const groups = new Map<string, SearchRow[]>();
  for (const r of rows) {
    const g = groups.get(r.deliveryGroup) ?? [];
    if (g.length < perGroup) g.push(r);
    groups.set(r.deliveryGroup, g);
  }
  const monthRank = (label: string) => {
    const d = Date.parse(`1 ${label}`);
    return Number.isNaN(d) ? Number.MAX_SAFE_INTEGER : d;
  };
  return [...groups.entries()]
    .sort((a, b) => monthRank(a[0]) - monthRank(b[0]))
    .map(([month, groupRows]) => ({ month, rows: groupRows }));
}

// Ambiguous town names pinned to the proven province/state. A bare
// "London" or "London, KY" must never silently become London, ON —
// it falls through to the geocoder, which shows choices.
const KNOWN_PLACE_PROVINCE: Record<string, string> = {
  london: "on", windsor: "on", wyoming: "on", evansville: "wi",
  elgin: "ia", hamilton: "on", chatham: "on", rochester: "in",
};

export function knownPlace(query: string) {
  const raw = query.trim().toLowerCase();
  const [townPart, provPart] = raw.split(",").map((p) => p.trim());
  const hit = TOWN_COORDS.get(townPart);
  if (!hit) return null;
  const pinned = KNOWN_PLACE_PROVINCE[townPart];
  if (pinned && provPart !== pinned) return null; // ambiguous or wrong province
  if (provPart && pinned && provPart !== pinned) return null;
  return { lat: hit.lat, lng: hit.lng, label: hit.town };
}

export type OriginCandidate = { lat: number; lng: number; label: string; detail?: string };

/** Instant dropdown suggestions from towns we already map.
 *
 * Typing in the location box must offer places to tap/confirm
 * (Adam 2026-12-28) instead of forcing a blind Search press.
 * Prefix matches rank first; ambiguous pinned towns carry their
 * province/state in the label so tapping one is an explicit
 * choice, never a silent guess.
 */
export function placeSuggestions(query: string, limit = 6): OriginCandidate[] {
  const q = query.trim().toLowerCase();
  if (q.length < 2) return [];
  const seen = new Set<string>();
  const scored: Array<{ score: number; c: OriginCandidate }> = [];
  for (const t of TOWN_COORDS.values()) {
    const name = t.town.toLowerCase();
    if (seen.has(name)) continue;
    seen.add(name);
    const score = name.startsWith(q) ? 0 : name.includes(q) ? 1 : -1;
    if (score < 0) continue;
    const pinned = KNOWN_PLACE_PROVINCE[name];
    scored.push({
      score,
      c: {
        lat: t.lat,
        lng: t.lng,
        label: pinned ? `${t.town}, ${pinned.toUpperCase()}` : t.town,
        detail: "Town we cover — tap to confirm",
      },
    });
  }
  return scored
    .sort((a, b) => a.score - b.score || a.c.label.localeCompare(b.c.label))
    .slice(0, limit)
    .map((s) => s.c);
}

/** Geocoder hits -> distinct origin choices, never a silent guess.
 *
 * A street address usually returns one hit. A bare town name can
 * return several same-name towns in different states/provinces;
 * those are returned as choices for the user to pick, deduped by
 * rounded coordinates and label.
 */
export function originCandidates(
  hits: Array<{ lat: string; lon: string; display_name: string }>,
  query = ""
): OriginCandidate[] {
  const seen = new Set<string>();
  const out: OriginCandidate[] = [];
  const q = query.trim().toLowerCase();
  for (const hit of hits ?? []) {
    const lat = Number(hit.lat);
    const lng = Number(hit.lon);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) continue;
    // Canada/U.S. relevant only, and the typed text must actually
    // start a name segment — Nominatim fuzzy junk ("Sim" ->
    // Baddhasima, Sim Smith Bridge, Arabia) never shows (Adam
    // 2026-12-28). Short queries rely on mapped towns instead.
    const display = hit.display_name ?? "";
    if (q) {
      if (!/(canada|united states)$/i.test(display.trim())) continue;
      if (q.length < 4) continue;
      const words = display.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
      const tokens = q.split(/[^a-z0-9]+/).filter((t) => t.length > 2);
      if (!tokens.every((t) => words.some((w) => w.startsWith(t)))) continue;
    }
    const label = hit.display_name.split(",").slice(0, 3).join(",").trim();
    const key = `${lat.toFixed(2)},${lng.toFixed(2)}|${label.toLowerCase()}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ lat, lng, label });
  }
  return out;
}
