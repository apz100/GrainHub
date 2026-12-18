// GrainTracker evidence helpers.
//
// The rules encoded here are deliberately conservative:
// - capacity shares are only calculated within one port, one unit, and
//   operating terminals with a cited capacity;
// - a commodity is "named" only when a source names it for that vessel;
// - basis is attached only to an exact company match in actual bid rows;
// - regional CGC receipts/stocks are never allocated to a company or port;
// - lineup calibration compares like-for-like regional windows and reports
//   sample size/error instead of presenting an exploratory fit as fact.

export type CapacityUnit = "metric_tonnes" | "bushels";
export type TerminalStatus = "operating" | "closed" | "idle" | "inactive" | "not_operating" | "unverified";

export interface TerminalCapacity {
  company: string;
  port: string;
  capacity: number | null;
  unit: CapacityUnit | null;
  status: TerminalStatus;
  sourceLabel: string;
  sourceUrl: string | null;
  capacityNote?: string;
}

export interface CapacityShare extends TerminalCapacity {
  sharePercent: number | null;
  denominator: number | null;
  denominatorUnit: CapacityUnit | null;
  completePortUnit: boolean;
}

/**
 * Add within-port capacity shares. A share is withheld when any operating
 * terminal at that port lacks the same-unit capacity, because a partial
 * denominator would overstate every known terminal's share.
 */
export function capacityShares(terminals: TerminalCapacity[]): CapacityShare[] {
  return terminals.map((terminal) => {
    const operatingAtPort = terminals.filter(
      (row) => row.port === terminal.port && row.status === "operating",
    );
    const completePortUnit =
      terminal.status === "operating" &&
      terminal.capacity != null &&
      terminal.unit != null &&
      operatingAtPort.every(
        (row) => row.capacity != null && row.unit === terminal.unit,
      );
    const denominator = completePortUnit
      ? operatingAtPort.reduce((sum, row) => sum + (row.capacity ?? 0), 0)
      : null;
    return {
      ...terminal,
      denominator,
      denominatorUnit: completePortUnit ? terminal.unit : null,
      completePortUnit,
      sharePercent:
        completePortUnit && denominator && terminal.capacity != null
          ? (terminal.capacity / denominator) * 100
          : null,
    };
  });
}

export interface DraughtEstimateInput {
  /** Positive when draught rises while loading; negative while discharging. */
  draughtChangeM: number;
  /** Published tonnes-per-centimetre immersion, when known. */
  tonnesPerCm?: number | null;
  lengthM?: number | null;
  beamM?: number | null;
  /** Waterplane coefficient. Great Lakes bulk carriers are full-form; the
   * default range below is an explicit uncertainty range, not a measurement. */
  waterplaneCoefficient?: number | null;
  waterDensityTPerM3?: number;
  /** Hard cap from deadweight/Seaway practical load, when known. */
  maxCargoTonnes?: number | null;
  /** AIS draught is manually entered and rounded; changes below this are noise. */
  minimumSignalM?: number;
}

export interface DraughtEstimate {
  direction: "loading" | "discharging" | "no_signal";
  tonnes: number;
  lowTonnes: number;
  highTonnes: number;
  tonnesPerCm: number | null;
  method: "published_tpc" | "hull_dimensions_estimate" | "insufficient_data";
  label: string;
}

/**
 * Estimate cargo tonnes from draught change.
 *
 * Published TPC: tonnes = |Δdraught in cm| × TPC.
 * Hull estimate: TPC ≈ L × B × Cw × density / 100. The returned range varies
 * Cw from 0.82 to 0.96 (or ±7.5% around a supplied coefficient/TPC) and is
 * still only an estimate: ballast, fuel, stores, trim, water density and
 * manually entered AIS draught can all move the number.
 */
export function estimateDraughtTonnes(input: DraughtEstimateInput): DraughtEstimate {
  const minimumSignalM = input.minimumSignalM ?? 0.1;
  const deltaM = Math.abs(input.draughtChangeM);
  const direction =
    deltaM < minimumSignalM
      ? "no_signal"
      : input.draughtChangeM > 0
        ? "loading"
        : "discharging";

  if (direction === "no_signal") {
    return {
      direction,
      tonnes: 0,
      lowTonnes: 0,
      highTonnes: 0,
      tonnesPerCm: input.tonnesPerCm ?? null,
      method: input.tonnesPerCm ? "published_tpc" : "insufficient_data",
      label: "No draught signal — change is within AIS rounding/noise.",
    };
  }

  let tonnesPerCm: number | null = null;
  let lowTpc: number | null = null;
  let highTpc: number | null = null;
  let method: DraughtEstimate["method"] = "insufficient_data";

  if (input.tonnesPerCm && input.tonnesPerCm > 0) {
    tonnesPerCm = input.tonnesPerCm;
    lowTpc = tonnesPerCm * 0.925;
    highTpc = tonnesPerCm * 1.075;
    method = "published_tpc";
  } else if (input.lengthM && input.beamM && input.lengthM > 0 && input.beamM > 0) {
    const density = input.waterDensityTPerM3 ?? 1.0;
    const coefficient = input.waterplaneCoefficient ?? 0.89;
    const tpcFor = (cw: number) => (input.lengthM! * input.beamM! * cw * density) / 100;
    tonnesPerCm = tpcFor(coefficient);
    lowTpc = tpcFor(input.waterplaneCoefficient ? coefficient * 0.925 : 0.82);
    highTpc = tpcFor(input.waterplaneCoefficient ? coefficient * 1.075 : 0.96);
    method = "hull_dimensions_estimate";
  }

  if (!tonnesPerCm || !lowTpc || !highTpc) {
    return {
      direction,
      tonnes: 0,
      lowTonnes: 0,
      highTonnes: 0,
      tonnesPerCm: null,
      method,
      label: "Draught direction only — no TPC or hull dimensions to estimate tonnes.",
    };
  }

  const cap = input.maxCargoTonnes && input.maxCargoTonnes > 0
    ? input.maxCargoTonnes
    : Number.POSITIVE_INFINITY;
  const tonnes = Math.min(cap, deltaM * 100 * tonnesPerCm);
  const lowTonnes = Math.min(cap, deltaM * 100 * lowTpc);
  const highTonnes = Math.min(cap, deltaM * 100 * highTpc);
  return {
    direction,
    tonnes: Math.round(tonnes),
    lowTonnes: Math.round(lowTonnes),
    highTonnes: Math.round(highTonnes),
    tonnesPerCm: Math.round(tonnesPerCm * 10) / 10,
    method,
    label:
      method === "published_tpc"
        ? "Estimated from draught change × published TPC; ballast/fuel/trim not separated."
        : "Estimated from draught change and hull dimensions; ballast/fuel/trim not separated.",
  };
}

export type CommodityEvidence =
  | "named_by_source"
  | "grain_not_typed"
  | "allocated_mix_estimate"
  | "unknown";

export interface CommodityNamingSource {
  name: string;
  url: string;
  cadence: string;
  fields: string;
  limitation: string;
}

export function commodityEvidenceLabel(evidence: CommodityEvidence): string {
  switch (evidence) {
    case "named_by_source":
      return "Commodity named by source";
    case "grain_not_typed":
      return "Grain confirmed; commodity not named";
    case "allocated_mix_estimate":
      return "Commodity split allocated from published mix — estimate";
    case "unknown":
      return "Commodity unknown";
  }
}

export interface RailReceiptSignal {
  label: string;
  valueKt: number | null;
  geography: "region" | "port" | "destination" | "network";
  period: string;
  sourceLabel: string;
  sourceUrl: string;
  limitation: string;
}

/** Rail/CGC receipts stay at their published geography; never company-level. */
export function railReceiptScopeLabel(signal: RailReceiptSignal): string {
  return `${signal.geography} total — not a company or terminal receipt`;
}

export interface BasisBidRow {
  company_name?: string | null;
  company?: string | null;
  location?: string | null;
  town?: string | null;
  commodity_name?: string | null;
  commodity?: string | null;
  basis?: number | null;
  basis_change?: number | null;
  currency?: string | null;
  quote_date?: string | null;
  captured_at?: string | null;
  delivery_label?: string | null;
}

const COMPANY_ALIASES: Record<string, string[]> = {
  "p&h": ["p&h", "parrish & heimbecker", "parrish and heimbecker"],
  bunge: ["bunge", "bunge canada"],
  g3: ["g3", "g3 canada"],
  richardson: ["richardson", "richardson international"],
  "superior elevator": ["superior elevator", "superior elevator ulc"],
};

function normalizeCompany(value: string): string {
  return value
    .toLowerCase()
    .replace(/\b(company|co|inc|ltd|limited|ulc|canada)\b/g, " ")
    .replace(/[^a-z0-9&]+/g, " ")
    .trim()
    .replace(/\s+/g, " ");
}

/**
 * Return basis rows only for an exact/alias company match. Similar names,
 * regional averages and other companies' bids are intentionally excluded.
 */
export function basisRowsForCompany<T extends BasisBidRow>(
  company: string,
  rows: T[],
): T[] {
  const wanted = new Set(
    (COMPANY_ALIASES[normalizeCompany(company)] ?? [company]).map(normalizeCompany),
  );
  return rows.filter((row) => {
    const rowCompany = row.company_name ?? row.company ?? "";
    return wanted.has(normalizeCompany(rowCompany)) && typeof row.basis === "number";
  });
}

export interface CalibrationObservation {
  /** Vessel lineup booked for the matching CGC window, kt. */
  lineupKt: number;
  /** Actual CGC exports + domestic shipments in that window, kt. */
  actualShipmentsKt: number;
  /** CGC receipts in that window, kt. */
  receiptsKt: number;
  /** Actual stock change over the window, kt (negative = draw). */
  stockChangeKt: number;
}

export interface CalibrationSummary {
  observations: number;
  meanLineupKt: number | null;
  meanActualShipmentsKt: number | null;
  shipmentCoveragePercent: number | null;
  meanAbsoluteErrorKt: number | null;
  biasKt: number | null;
  meanReceiptsKt: number | null;
  meanStockChangeKt: number | null;
  status: "insufficient_sample" | "exploratory" | "usable";
  label: string;
}

/**
 * Calibrate lineup against CGC shipments, while keeping receipts and stock
 * change separate. Stock change alone is not vessel loading: receipts and
 * domestic shipments also move stocks.
 */
export function calibrateLineup(
  observations: CalibrationObservation[],
): CalibrationSummary {
  const rows = observations.filter(
    (row) =>
      Number.isFinite(row.lineupKt) &&
      Number.isFinite(row.actualShipmentsKt) &&
      Number.isFinite(row.receiptsKt) &&
      Number.isFinite(row.stockChangeKt),
  );
  if (rows.length === 0) {
    return {
      observations: 0,
      meanLineupKt: null,
      meanActualShipmentsKt: null,
      shipmentCoveragePercent: null,
      meanAbsoluteErrorKt: null,
      biasKt: null,
      meanReceiptsKt: null,
      meanStockChangeKt: null,
      status: "insufficient_sample",
      label: "No matched lineup/CGC windows yet — calibration not claimed.",
    };
  }
  const mean = (values: number[]) => values.reduce((a, b) => a + b, 0) / values.length;
  const meanLineupKt = mean(rows.map((row) => row.lineupKt));
  const meanActualShipmentsKt = mean(rows.map((row) => row.actualShipmentsKt));
  const status = rows.length < 4 ? "insufficient_sample" : rows.length < 12 ? "exploratory" : "usable";
  return {
    observations: rows.length,
    meanLineupKt: Math.round(meanLineupKt * 10) / 10,
    meanActualShipmentsKt: Math.round(meanActualShipmentsKt * 10) / 10,
    shipmentCoveragePercent:
      meanActualShipmentsKt > 0
        ? Math.round((meanLineupKt / meanActualShipmentsKt) * 1000) / 10
        : null,
    meanAbsoluteErrorKt:
      Math.round(mean(rows.map((row) => Math.abs(row.lineupKt - row.actualShipmentsKt))) * 10) / 10,
    biasKt: Math.round(mean(rows.map((row) => row.lineupKt - row.actualShipmentsKt)) * 10) / 10,
    meanReceiptsKt: Math.round(mean(rows.map((row) => row.receiptsKt)) * 10) / 10,
    meanStockChangeKt: Math.round(mean(rows.map((row) => row.stockChangeKt)) * 10) / 10,
    status,
    label:
      status === "usable"
        ? "Matched regional lineup vs CGC shipments; receipts shown separately."
        : "Exploratory only — too few matched windows to treat as a calibration factor.",
  };
}
