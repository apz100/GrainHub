/**
 * Risk-averse incremental-selling rules — pure functions, real data only.
 *
 * Input is a daily series built from captured cash bids (median bid
 * per day, one currency, never blended). Orientation (Adam, Dec 28):
 * sell in tranches, never all at once — take the next tranche at
 * current prices when prices are up a fair amount over recent weeks /
 * months, and place the following tranches at targets above current
 * prices. Nothing is forecast; rules are labelled everywhere shown.
 */

export type DailyPoint = { date: string; cashPerBu: number; bidCount: number };

export type TargetRung = {
  pctAboveCurrent: number;
  pricePerBu: number;
  /** Share of unsold crop suggested for this rung. */
  tranchePctOfUnsold: number;
};

export type IncrementalPlan = {
  action: "sell-next-tranche" | "wait-for-targets" | "hold-set-targets" | "none";
  /** Share of unsold crop to sell now at current prices; 0 = none now. Capped, never all-in. */
  sellNowPctOfUnsold: number;
  targetLadder: TargetRung[];
  summary: string;
};

export type TechnicalSignal = {
  state: "sell-next-tranche" | "watch" | "hold-off" | "not-enough-history";
  score: number;
  reasons: string[];
  latest: number | null;
  latestDate: string | null;
  maShort: number | null;
  maLong: number | null;
  support: number | null;
  resistance: number | null;
  rangePositionPct: number | null;
  change7dPct: number | null;
  change20dPct: number | null;
  change60dPct: number | null;
  change30dPct: number | null;
  plan: IncrementalPlan;
  twoDayReversal: boolean;
  days: number;
};

/** Median cash bid per capture day from history points, one currency. */
export function dailyMedianSeries(
  points: { date?: string | null; cash_price_bu?: number | null; currency?: string | null }[],
  currency: "CAD" | "USD",
): DailyPoint[] {
  const byDay = new Map<string, number[]>();
  for (const p of points) {
    if ((p.currency ?? "").toUpperCase() !== currency) continue;
    const day = (p.date ?? "").slice(0, 10);
    const cash = p.cash_price_bu;
    if (!day || cash == null || !Number.isFinite(cash) || cash <= 0) continue;
    byDay.set(day, [...(byDay.get(day) ?? []), cash]);
  }
  return [...byDay.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, values]) => {
      const sorted = [...values].sort((a, b) => a - b);
      const mid = Math.floor(sorted.length / 2);
      const median =
        sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
      return { date, cashPerBu: median, bidCount: values.length };
    });
}

function movingAverage(values: number[], window: number): number | null {
  if (values.length < window) return null;
  const slice = values.slice(-window);
  return slice.reduce((s, v) => s + v, 0) / window;
}

function pctChange(values: number[], back: number): number | null {
  if (values.length <= back) return null;
  const prior = values[values.length - 1 - back];
  if (!prior) return null;
  return ((values[values.length - 1] - prior) / prior) * 100;
}

export function technicalSignal(series: DailyPoint[]): TechnicalSignal {
  const values = series.map((p) => p.cashPerBu);
  const base: TechnicalSignal = {
    state: "not-enough-history", score: 0, reasons: [],
    latest: values.at(-1) ?? null, latestDate: series.at(-1)?.date ?? null,
    maShort: movingAverage(values, 5), maLong: movingAverage(values, 20),
    support: null, resistance: null, rangePositionPct: null,
    change7dPct: pctChange(values, 7), change20dPct: pctChange(values, 20),
    change60dPct: pctChange(values, 60), change30dPct: pctChange(values, 30),
    plan: { action: "none", sellNowPctOfUnsold: 0, targetLadder: [],
      summary: "Not enough captured history to suggest tranches — no plan invented from thin data." },
    twoDayReversal: false, days: series.length,
  };
  if (series.length < 10) {
    base.reasons.push(
      `Only ${series.length} captured day${series.length === 1 ? "" : "s"} of history — no signal invented from thin data.`,
    );
    return base;
  }

  // Support/resistance from the captured window before the latest day,
  // so today's bid is judged against the range it is breaking into.
  const prior = values.slice(0, -1);
  base.support = Math.min(...prior);
  base.resistance = Math.max(...prior);
  const span = base.resistance - base.support;
  base.rangePositionPct =
    span > 0 && base.latest !== null
      ? Math.min(100, Math.max(0, ((base.latest - base.support) / span) * 100))
      : null;

  // Two-day reversal: new window high, then two down days (AgChieve's
  // classic sell-signal pattern, stated plainly).
  const last3 = values.slice(-3);
  base.twoDayReversal =
    last3.length === 3 &&
    last3[0] >= Math.max(...values.slice(0, -2)) &&
    last3[1] < last3[0] &&
    last3[2] < last3[1];

  let score = 0;
  const reasons: string[] = [];
  if (base.maShort !== null && base.maLong !== null) {
    if (base.maShort > base.maLong) { score += 1; reasons.push("Short-term average (5 captured days) is above the 20-day average — trend is up."); }
    else { score -= 1; reasons.push("Short-term average (5 captured days) is below the 20-day average — trend is down."); }
  }
  if (base.rangePositionPct !== null) {
    if (base.rangePositionPct >= 80) { score += 2; reasons.push(`Median bid sits in the top ${Math.round(100 - base.rangePositionPct)}% of its captured range — strength to sell into.`); }
    else if (base.rangePositionPct <= 20) { score -= 2; reasons.push("Median bid sits near the bottom of its captured range — selling here locks in the low end."); }
    else reasons.push(`Median bid is mid-range (${Math.round(base.rangePositionPct)}% of the captured range).`);
  }
  if (base.latest !== null && base.resistance !== null && base.latest >= base.resistance) {
    score += 1; reasons.push("Median bid is at or above prior resistance — a breakout level buyers are paying.");
  }
  if (base.twoDayReversal) {
    score += 2; reasons.push("Two-day reversal off a window high — the classic chart sell signal; highs rarely hold long.");
  }
  // Weeks/months move is the main trigger: a fair run-up is when a
  // risk-averse seller takes the next tranche off the table.
  if (base.change20dPct !== null && base.change20dPct >= 5) {
    score += 2; reasons.push(`Median bid is up ${base.change20dPct.toFixed(1)}% over the last 20 captured days — a fair run-up to sell a tranche into.`);
  } else if (base.change20dPct !== null && base.change20dPct >= 2.5) {
    score += 1; reasons.push(`Median bid is up ${base.change20dPct.toFixed(1)}% over the last 20 captured days.`);
  } else if (base.change20dPct !== null && base.change20dPct <= -5) {
    score -= 2; reasons.push(`Median bid is down ${Math.abs(base.change20dPct).toFixed(1)}% over the last 20 captured days — no rush to sell into weakness.`);
  }
  if (base.change60dPct !== null && base.change60dPct >= 8) {
    score += 2; reasons.push(`Median bid is up ${base.change60dPct.toFixed(1)}% over the last 60 captured days — prices have come a long way; bank a tranche.`);
  } else if (base.change60dPct !== null && base.change60dPct <= -8) {
    score -= 1; reasons.push(`Median bid is down ${Math.abs(base.change60dPct).toFixed(1)}% over the last 60 captured days.`);
  }
  if (base.change7dPct !== null && base.change7dPct >= 3) {
    score += 1; reasons.push(`Median bid is up ${base.change7dPct.toFixed(1)}% over the last 7 captured days.`);
  } else if (base.change7dPct !== null && base.change7dPct <= -3) {
    score -= 1; reasons.push(`Median bid is down ${Math.abs(base.change7dPct).toFixed(1)}% over the last 7 captured days.`);
  }

  base.score = score;
  base.reasons = reasons;
  const strength =
    (base.rangePositionPct !== null && base.rangePositionPct >= 70) ||
    (base.change20dPct !== null && base.change20dPct >= 4) ||
    (base.change60dPct !== null && base.change60dPct >= 6);
  base.state = score >= 3 && strength ? "sell-next-tranche" : score <= -2 ? "hold-off" : "watch";
  base.plan = incrementalPlan(base);
  return base;
}

/**
 * Incremental tranche plan from a signal. Risk-averse by design:
 * at most 20% of unsold crop suggested now, the rest stays for
 * targets above current prices (+5% / +10% / +15% of the real latest
 * median bid, labelled as targets, not forecasts). Weak markets sell
 * nothing now — targets are set so strength gets captured if it comes.
 */
export function incrementalPlan(signal: TechnicalSignal): IncrementalPlan {
  const latest = signal.latest;
  if (latest === null || signal.state === "not-enough-history") {
    return { action: "none", sellNowPctOfUnsold: 0, targetLadder: [],
      summary: "Not enough captured history to suggest tranches — no plan invented from thin data." };
  }
  const ladder: TargetRung[] = [5, 10, 15].map((pct) => ({
    pctAboveCurrent: pct,
    pricePerBu: Math.round(latest * (1 + pct / 100) * 100) / 100,
    tranchePctOfUnsold: 15,
  }));
  if (signal.state === "sell-next-tranche") {
    const strong =
      (signal.rangePositionPct !== null && signal.rangePositionPct >= 90) ||
      (signal.change60dPct !== null && signal.change60dPct >= 10) ||
      signal.twoDayReversal;
    const now = strong ? 20 : 15;
    return { action: "sell-next-tranche", sellNowPctOfUnsold: now, targetLadder: ladder,
      summary: `Prices are up a fair amount — consider selling the next tranche, about ${now}% of unsold crop, at current prices. Keep the rest for targets above today's price; never sell it all at once.` };
  }
  if (signal.state === "hold-off") {
    return { action: "hold-set-targets", sellNowPctOfUnsold: 0, targetLadder: ladder,
      summary: "Prices are weak — sell nothing now if you can wait. Set target alerts above today's price so the next tranche sells into strength, not weakness." };
  }
  return { action: "wait-for-targets", sellNowPctOfUnsold: 0, targetLadder: ladder,
    summary: "No strong run-up yet — hold the next tranche for a target above today's price, or sell a small tranche only if cash flow needs it." };
}

export type SaleMade = { tonnes: number; pricePerBu: number };

export type CropPosition = {
  projectedTonnes: number;
  soldTonnes: number;
  unsoldTonnes: number;
  pctSold: number;
  /** Tonne-weighted average price of sales already made, $/bu. */
  weightedAvgSoldPerBu: number | null;
  oversold: boolean;
};

/** Farmer-entered position only — no defaults invented. */
export function cropPosition(projectedTonnes: number, sales: SaleMade[]): CropPosition | null {
  if (!Number.isFinite(projectedTonnes) || projectedTonnes <= 0) return null;
  const valid = sales.filter((s) => Number.isFinite(s.tonnes) && s.tonnes > 0 && Number.isFinite(s.pricePerBu) && s.pricePerBu > 0);
  const soldTonnes = valid.reduce((sum, s) => sum + s.tonnes, 0);
  return {
    projectedTonnes,
    soldTonnes,
    unsoldTonnes: Math.max(0, projectedTonnes - soldTonnes),
    pctSold: (soldTonnes / projectedTonnes) * 100,
    weightedAvgSoldPerBu: soldTonnes > 0
      ? valid.reduce((sum, s) => sum + s.tonnes * s.pricePerBu, 0) / soldTonnes
      : null,
    oversold: soldTonnes > projectedTonnes,
  };
}

export type TrancheRow = {
  label: string;
  pricePerBu: number;
  pctOfUnsold: number;
  tonnes: number;
};

export type TrancheMath = {
  rows: TrancheRow[];
  /** Blended $/bu across sales already made + every tranche if all fill. */
  blendedAvgIfAllFillPerBu: number | null;
  remainingTonnesAfterPlan: number;
};

/** Tranche tonnes at current + target prices, blended average if they fill. */
export function trancheMath(
  position: CropPosition,
  currentPricePerBu: number | null,
  plan: IncrementalPlan,
): TrancheMath {
  const rows: TrancheRow[] = [];
  if (currentPricePerBu !== null && plan.sellNowPctOfUnsold > 0) {
    rows.push({ label: "Sell next tranche now", pricePerBu: currentPricePerBu,
      pctOfUnsold: plan.sellNowPctOfUnsold,
      tonnes: (position.unsoldTonnes * plan.sellNowPctOfUnsold) / 100 });
  }
  for (const rung of plan.targetLadder) {
    rows.push({ label: `Target +${rung.pctAboveCurrent}%`, pricePerBu: rung.pricePerBu,
      pctOfUnsold: rung.tranchePctOfUnsold,
      tonnes: (position.unsoldTonnes * rung.tranchePctOfUnsold) / 100 });
  }
  const plannedTonnes = rows.reduce((sum, r) => sum + r.tonnes, 0);
  const totalTonnes = position.soldTonnes + plannedTonnes;
  const blended = totalTonnes > 0 && (position.soldTonnes === 0 || position.weightedAvgSoldPerBu !== null)
    ? ((position.weightedAvgSoldPerBu ?? 0) * position.soldTonnes +
        rows.reduce((sum, r) => sum + r.tonnes * r.pricePerBu, 0)) / totalTonnes
    : null;
  return { rows, blendedAvgIfAllFillPerBu: blended,
    remainingTonnesAfterPlan: Math.max(0, position.unsoldTonnes - plannedTonnes) };
}
