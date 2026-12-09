// Pivot for county acreage rows, shared by the browser + detail pages.
//
// The API returns one row per (county, class, measure) with the value
// as published ("77,500" — strings, never re-parsed). The table shows
// one row per (county, class) with planted / harvested side by side.
// Class is the short_desc without its " - ACRES PLANTED / HARVESTED"
// suffix ("CORN", "CORN, SILAGE", "WHEAT, WINTER"). Values are never
// summed: harvested includes grain + silage splits, and state rows
// carry several survey vintages — adding them would invent a total.
// If a (county, class, measure) ever repeats, both values are shown
// joined with " · " rather than one silently overwriting the other.

export type AcreageRecord = {
  commodity?: string | null;
  short_desc?: string | null;
  state?: string | null;
  county?: string | null;
  value?: string | number | null;
  unit?: string | null;
  measure?: string | null;
};

export type AcreagePivotRow = {
  county: string;
  className: string;
  planted: string[];
  harvested: string[];
};

export function classNameOf(shortDesc: string | null | undefined): string {
  // Strip the measure suffix, then a trailing ", GRAIN": NASS
  // publishes planted corn as "CORN - ACRES PLANTED" but harvested
  // corn as "CORN, GRAIN - ACRES HARVESTED" (sorghum the same way),
  // so without this planted and harvested would land on separate
  // rows and never sit side by side. Only ", GRAIN" is normalised —
  // real classes (WHEAT, WINTER / SPRING, SILAGE, IRRIGATED) stay
  // apart, because they are different crops in the same county.
  return (shortDesc ?? "")
    .replace(/ - ACRES PLANTED$/, "")
    .replace(/ - ACRES HARVESTED$/, "")
    .replace(/, GRAIN$/, "")
    .trim();
}

export function formatAcreageValue(value: string | number | null | undefined): string {
  if (value == null || value === "") return "-";
  return String(value);
}

export function pivotAcreage(records: AcreageRecord[]): AcreagePivotRow[] {
  const byKey = new Map<string, AcreagePivotRow>();
  const order: AcreagePivotRow[] = [];
  for (const record of records) {
    const county = (record.county ?? "").trim();
    if (!county) continue;
    const className = classNameOf(record.short_desc) || "All classes";
    const key = `${county}||${className}`;
    let row = byKey.get(key);
    if (!row) {
      row = { county, className, planted: [], harvested: [] };
      byKey.set(key, row);
      order.push(row);
    }
    const value = formatAcreageValue(record.value);
    if (record.measure === "planted") row.planted.push(value);
    else if (record.measure === "harvested") row.harvested.push(value);
  }
  order.sort((a, b) =>
    a.county.localeCompare(b.county) || a.className.localeCompare(b.className),
  );
  return order;
}

/** Title-case a NASS state name ("NEW HAMPSHIRE" -> "New Hampshire"). */
export function titleCaseState(state: string): string {
  return state
    .toLowerCase()
    .split(" ")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}
