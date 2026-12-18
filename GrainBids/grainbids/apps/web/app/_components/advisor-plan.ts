/**
 * GrainBids Advisor MVP — rules-based marketing plan (no LLM).
 *
 * Honest labelling: every price input comes from the live board or
 * the farmer's own numbers. Guidance is a transparent rule set over
 * breakeven, target, storage, cash-flow need, and live basis — it
 * is a planning aid, not a price forecast or financial advice.
 */

export type RiskTolerance = "low" | "medium" | "high";

export type AdvisorInputs = {
  crop: string;
  acres: number | null;
  yieldBuPerAcre: number | null;
  bushelsOverride: number | null;
  storageBu: number | null;
  cashNeeded: number | null;
  cashNeededBy: string;
  breakevenPerBu: number | null;
  targetCashPerBu: number | null;
  targetBasisPerBu: number | null;
  percentSold: number;
  risk: RiskTolerance;
};

export type LiveMarket = {
  bestCashPerBu: number | null;
  bestCashLabel: string | null;
  bestBasisPerBu: number | null;
  medianCashPerBu?: number | null;
  bidCount?: number;
  medianBasisPerBu: number | null;
  basisChangeTop: number | null;
  currency: string | null;
  asOf: string | null;
};

export type PlanTranche = {
  label: string;
  percent: number;
  bushels: number;
  trigger: string;
};

export type AdvisorPlan = {
  totalBushels: number | null;
  unsoldBushels: number | null;
  storageShortfallBu: number | null;
  mustSellForCashBu: number | null;
  marginAtBestCashPerBu: number | null;
  guidance: "sell" | "scale-in" | "hold" | "insufficient-data";
  guidanceReasons: string[];
  tranches: PlanTranche[];
};

function positive(n: number | null): number | null {
  return n !== null && Number.isFinite(n) && n > 0 ? n : null;
}

export function totalBushels(inputs: AdvisorInputs): number | null {
  const override = positive(inputs.bushelsOverride);
  if (override !== null) return Math.round(override);
  const acres = positive(inputs.acres);
  const yld = positive(inputs.yieldBuPerAcre);
  if (acres === null || yld === null) return null;
  return Math.round(acres * yld);
}

export function buildPlan(inputs: AdvisorInputs, live: LiveMarket): AdvisorPlan {
  const total = totalBushels(inputs);
  const soldPct = Math.min(100, Math.max(0, inputs.percentSold || 0));
  const unsold = total === null ? null : Math.round(total * (1 - soldPct / 100));
  const storage = positive(inputs.storageBu);
  const storageShortfall =
    unsold !== null && storage !== null ? Math.max(0, unsold - storage) : null;
  const cashNeeded = positive(inputs.cashNeeded);
  const mustSellForCash =
    cashNeeded !== null && live.bestCashPerBu !== null && live.bestCashPerBu > 0
      ? Math.ceil(cashNeeded / live.bestCashPerBu)
      : null;
  const breakeven = positive(inputs.breakevenPerBu);
  const margin =
    breakeven !== null && live.bestCashPerBu !== null
      ? live.bestCashPerBu - breakeven
      : null;

  const reasons: string[] = [];
  let score = 0; // >0 lean sell, <0 lean hold
  if (live.bestCashPerBu === null) {
    return {
      totalBushels: total,
      unsoldBushels: unsold,
      storageShortfallBu: storageShortfall,
      mustSellForCashBu: null,
      marginAtBestCashPerBu: null,
      guidance: "insufficient-data",
      guidanceReasons: ["No fresh live bid for this crop on today's board — no guidance invented."],
      tranches: [],
    };
  }
  if (margin !== null) {
    if (margin > 0) { score += 2; reasons.push(`Best cash is $${margin.toFixed(2)}/bu over your breakeven.`); }
    else { score -= 2; reasons.push(`Best cash is $${Math.abs(margin).toFixed(2)}/bu under your breakeven.`); }
  }
  const target = positive(inputs.targetCashPerBu);
  if (target !== null) {
    if (live.bestCashPerBu >= target) { score += 2; reasons.push("Best cash has hit your target price."); }
    else reasons.push(`Best cash is $${(target - live.bestCashPerBu).toFixed(2)}/bu below your target.`);
  }
  const targetBasis = inputs.targetBasisPerBu;
  if (targetBasis !== null && live.bestBasisPerBu !== null) {
    if (live.bestBasisPerBu >= targetBasis) { score += 1; reasons.push("Best basis has hit your target basis."); }
    else reasons.push("Best basis is below your target basis.");
  }
  if (live.bestBasisPerBu !== null && live.medianBasisPerBu !== null) {
    if (live.bestBasisPerBu > live.medianBasisPerBu + 0.1) {
      score += 1; reasons.push("Best basis is well above the board median — local demand is paying up.");
    } else if (live.bestBasisPerBu < live.medianBasisPerBu - 0.1) {
      score -= 1; reasons.push("Best basis is under the board median — basis may have room to improve.");
    }
  }
  if (live.basisChangeTop !== null && live.basisChangeTop >= 0.1) {
    score += 1; reasons.push("Basis is moving up at the top of the board — strength to sell into.");
  }
  if (storageShortfall !== null && storageShortfall > 0) {
    score += 2; reasons.push(`${storageShortfall.toLocaleString()} bu unsold exceeds your storage — that grain needs a home.`);
  }
  if (mustSellForCash !== null && unsold !== null && mustSellForCash > 0) {
    reasons.push(`Cash-flow need equals about ${mustSellForCash.toLocaleString()} bu at today's best cash${inputs.cashNeededBy ? ` (needed by ${inputs.cashNeededBy})` : ""}.`);
    if (mustSellForCash >= unsold * 0.5) score += 1;
  }
  if (inputs.risk === "low") score += 1;
  if (inputs.risk === "high") score -= 1;

  const guidance = score >= 3 ? "sell" : score <= -2 ? "hold" : "scale-in";

  const splits =
    guidance === "sell" ? [50, 30, 20] : guidance === "hold" ? [10, 30, 60] : [25, 35, 40];
  const triggers = [
    target !== null ? `At or above your $${target.toFixed(2)} target` : "At today's best cash or better",
    targetBasis !== null ? `When basis hits ${targetBasis >= 0 ? "+" : ""}$${targetBasis.toFixed(2)}` : "On the next basis improvement",
    "Final tranche — clear before new crop / storage pressure",
  ];
  const tranches: PlanTranche[] =
    unsold === null
      ? []
      : splits.map((percent, i) => {
          const prior = splits.slice(0, i).reduce((sum, pct) => sum + Math.round((unsold * pct) / 100), 0);
          return {
            label: `Tranche ${i + 1}`,
            percent,
            bushels: i === splits.length - 1 ? unsold - prior : Math.round((unsold * percent) / 100),
            trigger: triggers[i],
          };
        });

  return {
    totalBushels: total,
    unsoldBushels: unsold,
    storageShortfallBu: storageShortfall,
    mustSellForCashBu: mustSellForCash,
    marginAtBestCashPerBu: margin,
    guidance,
    guidanceReasons: reasons,
    tranches,
  };
}
