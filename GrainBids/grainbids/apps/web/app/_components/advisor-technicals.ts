/**
 * Advisor charting / sell-signal rules (AgChieve-style technicals,
 * GrainFox-style personalization) — pure functions, real data only.
 *
 * Input is a daily series built from captured cash bids (median bid
 * per day, one currency, never blended). Nothing is forecast: the
 * signal is a transparent rule set over trend, moving averages,
 * support/resistance, range position and reversal pattern, labelled
 * rules-based everywhere it is shown.
 */

export type DailyPoint = { date: string; cashPerBu: number; bidCount: number };

export type TechnicalSignal = {
  state: "sell-window" | "watch" | "hold-off" | "not-enough-history";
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
  change30dPct: number | null;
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
    change7dPct: pctChange(values, 7), change30dPct: pctChange(values, 30),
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
  if (base.change7dPct !== null && base.change7dPct >= 3) {
    score += 1; reasons.push(`Median bid is up ${base.change7dPct.toFixed(1)}% over the last 7 captured days.`);
  } else if (base.change7dPct !== null && base.change7dPct <= -3) {
    score -= 1; reasons.push(`Median bid is down ${Math.abs(base.change7dPct).toFixed(1)}% over the last 7 captured days.`);
  }

  base.score = score;
  base.reasons = reasons;
  base.state = score >= 3 ? "sell-window" : score <= -2 ? "hold-off" : "watch";
  return base;
}
