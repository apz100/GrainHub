// Browser-local saved locations + bid watchlist for /best-bids.
// Location never leaves the browser (standing rule): these live in
// localStorage only, no account, no server copy. Account watchlists
// and saved searches (BidsPro) remain the synced option.

export type SavedLocation = {
  id: string;
  name: string;
  lat: number;
  lng: number;
  label: string;
  radiusKm: number;
  commodities: string[];
};

export type WatchItem = {
  key: string;
  label: string; // Company – Town, as displayed
  commodity: string;
};

export const SAVED_LOCATIONS_KEY = "grainbids.saved-locations.v1";
export const WATCHLIST_KEY = "grainbids.watchlist.v1";
const MAX_SAVED = 12;
const MAX_WATCH = 50;

function isFiniteNumber(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v);
}

export function parseSavedLocations(raw: string | null): SavedLocation[] {
  if (!raw) return [];
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    const out: SavedLocation[] = [];
    for (const item of parsed) {
      if (!item || typeof item !== "object") continue;
      const r = item as Record<string, unknown>;
      if (!isFiniteNumber(r.lat) || !isFiniteNumber(r.lng)) continue;
      if (Math.abs(r.lat) > 90 || Math.abs(r.lng) > 180) continue;
      const label = typeof r.label === "string" && r.label.trim() ? r.label.trim() : "Saved place";
      out.push({
        id: typeof r.id === "string" && r.id ? r.id : `${r.lat},${r.lng}`,
        name: typeof r.name === "string" && r.name.trim() ? r.name.trim().slice(0, 60) : label,
        lat: r.lat,
        lng: r.lng,
        label,
        radiusKm: isFiniteNumber(r.radiusKm) ? Math.min(500, Math.max(10, Math.round(r.radiusKm))) : 100,
        commodities: Array.isArray(r.commodities)
          ? r.commodities.filter((c): c is string => typeof c === "string").slice(0, 6)
          : [],
      });
      if (out.length >= MAX_SAVED) break;
    }
    return out;
  } catch {
    return [];
  }
}

/** Insert or replace (same rounded coords + name), newest first, capped. */
export function upsertSavedLocation(list: SavedLocation[], next: SavedLocation): SavedLocation[] {
  const same = (a: SavedLocation) =>
    a.name.toLowerCase() === next.name.toLowerCase() &&
    Math.abs(a.lat - next.lat) < 0.001 &&
    Math.abs(a.lng - next.lng) < 0.001;
  return [next, ...list.filter((a) => !same(a))].slice(0, MAX_SAVED);
}

export function removeSavedLocation(list: SavedLocation[], id: string): SavedLocation[] {
  return list.filter((a) => a.id !== id);
}

export function watchKey(label: string, commodity: string): string {
  return `${label.trim().toLowerCase()}|${commodity.trim().toLowerCase()}`;
}

export function parseWatchlist(raw: string | null): WatchItem[] {
  if (!raw) return [];
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    const out: WatchItem[] = [];
    const seen = new Set<string>();
    for (const item of parsed) {
      if (!item || typeof item !== "object") continue;
      const r = item as Record<string, unknown>;
      if (typeof r.label !== "string" || !r.label.trim()) continue;
      if (typeof r.commodity !== "string" || !r.commodity.trim()) continue;
      const key = watchKey(r.label, r.commodity);
      if (seen.has(key)) continue;
      seen.add(key);
      out.push({ key, label: r.label.trim(), commodity: r.commodity.trim() });
      if (out.length >= MAX_WATCH) break;
    }
    return out;
  } catch {
    return [];
  }
}

export function toggleWatchItem(list: WatchItem[], label: string, commodity: string): WatchItem[] {
  const key = watchKey(label, commodity);
  if (list.some((w) => w.key === key)) return list.filter((w) => w.key !== key);
  return [{ key, label: label.trim(), commodity: commodity.trim() }, ...list].slice(0, MAX_WATCH);
}

export function isWatched(list: WatchItem[], label: string, commodity: string): boolean {
  return list.some((w) => w.key === watchKey(label, commodity));
}
