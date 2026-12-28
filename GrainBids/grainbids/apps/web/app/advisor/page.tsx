"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import {
  buildPlan,
  type AdvisorInputs,
  type LiveMarket,
  type RiskTolerance,
} from "../_components/advisor-plan";
import AdvisorSignals from "../_components/advisor-signals";

const CROPS = ["Corn", "Soybeans", "Wheat", "Oats", "Canola"];

type Row = {
  company_name?: string | null;
  town?: string | null;
  location?: string | null;
  source_name?: string | null;
  cash_price_bu?: number | null;
  basis?: number | null;
  basis_change?: number | null;
  currency?: string | null;
  captured_at?: string | null;
  quote_date?: string | null;
};

function num(v: string): number | null {
  const n = parseFloat(v);
  return Number.isFinite(n) ? n : null;
}

export default function AdvisorPage() {
  const [crop, setCrop] = useState("Corn");
  const [currency, setCurrency] = useState<"CAD" | "USD">("CAD");
  const [savedNote, setSavedNote] = useState("");
  const [showFarmDetails, setShowFarmDetails] = useState(false);
  const [showPlanDetails, setShowPlanDetails] = useState(false);
  const [form, setForm] = useState({
    acres: "", yieldBu: "", bushels: "", storage: "", cashNeeded: "",
    cashBy: "", breakeven: "", targetCash: "", targetBasis: "",
    percentSold: "0",
  });
  const [risk, setRisk] = useState<RiskTolerance>("low");
  const [live, setLive] = useState<LiveMarket | null>(null);
  const [liveState, setLiveState] = useState<"loading" | "ok" | "failed">("loading");

  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem("grainbids-advisor-plan-v1") || "null");
      if (saved?.form) setForm((f) => ({ ...f, ...saved.form }));
      if (saved?.currency === "CAD" || saved?.currency === "USD") setCurrency(saved.currency);
      if (CROPS.includes(saved?.crop)) setCrop(saved.crop);
    } catch { /* optional */ }
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLiveState("loading");
    fetch(
      `${API_BASE}/api/normalized-prices/preview?commodity=${encodeURIComponent(crop)}&currency=${currency}&sort=cash_bu_desc&limit=60`,
      { cache: "no-store", headers: buildApiHeaders() }
    )
      .then(async (res) => {
        if (!res.ok) throw new Error(String(res.status));
        const payload = await res.json();
        const rows: Row[] = Array.isArray(payload) ? payload : payload.rows ?? [];
        const priced = rows.filter((r) => (r.cash_price_bu ?? 0) > 0 && r.currency === currency); // never blend CAD/USD
        if (!priced.length) throw new Error("empty");
        const best = priced[0];
        const bases = priced.map((r) => r.basis).filter((b): b is number => b !== null && b !== undefined).sort((a, b) => a - b);
        const changes = priced.map((r) => r.basis_change).filter((b): b is number => b !== null && b !== undefined);
        if (cancelled) return;
        setLive({
          bestCashPerBu: best.cash_price_bu ?? null,
          bestCashLabel: best.company_name && best.town ? `${best.company_name} – ${best.town}` : best.company_name ?? best.town ?? best.location ?? best.source_name ?? null,
          bestBasisPerBu: bases.length ? bases[bases.length - 1] : null,
          medianBasisPerBu: bases.length ? bases[Math.floor(bases.length / 2)] : null,
          basisChangeTop: changes.length ? Math.max(...changes) : null,
          medianCashPerBu: (() => { const v = priced.map((r) => r.cash_price_bu).filter((b): b is number => b != null).sort((a, b) => a - b); return v.length ? v[Math.floor(v.length / 2)] : null; })(),
          bidCount: priced.length,
          currency,
          asOf: best.quote_date ?? best.captured_at ?? null,
        });
        setLiveState("ok");
      })
      .catch(() => { if (!cancelled) { setLive(null); setLiveState("failed"); } });
    return () => { cancelled = true; };
  }, [crop, currency]);

  const inputs: AdvisorInputs = {
    crop,
    acres: num(form.acres),
    yieldBuPerAcre: num(form.yieldBu),
    bushelsOverride: num(form.bushels),
    storageBu: num(form.storage),
    cashNeeded: num(form.cashNeeded),
    cashNeededBy: form.cashBy,
    breakevenPerBu: num(form.breakeven),
    targetCashPerBu: num(form.targetCash),
    targetBasisPerBu: num(form.targetBasis),
    percentSold: num(form.percentSold) ?? 0,
    risk,
  };
  const plan = useMemo(
    () => (live ? buildPlan(inputs, live) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [live, JSON.stringify(inputs)]
  );

  const field = (label: string, key: keyof typeof form, type = "number", placeholder = "") => (
    <label className="block text-sm">
      <span className="font-semibold text-field-900">{label}</span>
      <input
        type={type}
        inputMode={type === "number" ? "decimal" : undefined}
        value={form[key]}
        placeholder={placeholder}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
        className="mt-1.5 w-full rounded-lg border border-field-900/30 bg-field-50 px-3 py-2.5 font-medium text-ink shadow-sm outline-none focus:border-field-700 focus:ring-2 focus:ring-field-200"
      />
    </label>
  );

  return (
    <main className="mx-auto max-w-5xl px-4 py-10">
      <p className="gb-eyebrow">Advisor · rules-based, not a forecast</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight text-field-900 sm:text-4xl">Build your marketing plan</h1>
      <p className="mt-2 max-w-3xl text-sm leading-6 text-field-800/80 sm:text-base sm:leading-7">
        Enter your crop, storage, cash-flow needs, and breakeven. GrainBids compares them
        with today&apos;s live bids and basis to build a target-price selling plan.
        Rules-based planning aid — not a price forecast or financial advice.
      </p>

      <section className="mt-8 grid gap-6 md:grid-cols-2">
        <div className="gb-card border-field-900/25 p-5">
          <h2 className="text-xl font-semibold text-field-900">Your farm</h2>
          <label className="mt-4 block text-sm">
            <span className="font-semibold text-field-900">Crop</span>
            <select value={crop} onChange={(e) => setCrop(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-field-900/30 bg-field-50 px-3 py-2.5 font-medium text-ink shadow-sm outline-none focus:border-field-700 focus:ring-2 focus:ring-field-200">
              {CROPS.map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <label className="mt-4 block text-sm"><span className="font-semibold text-field-900">Currency (never blended)</span>
            <select value={currency} onChange={(e) => setCurrency(e.target.value as "CAD" | "USD")} className="mt-1.5 w-full rounded-lg border border-field-900/30 bg-field-50 px-3 py-2.5 font-medium text-ink shadow-sm outline-none focus:border-field-700 focus:ring-2 focus:ring-field-200">
              <option value="CAD">CAD</option><option value="USD">USD</option>
            </select></label>
          <button onClick={() => setShowFarmDetails(!showFarmDetails)} aria-expanded={showFarmDetails}
            className="mt-4 font-bold text-field-800 underline decoration-wheat decoration-2 underline-offset-4">
            {showFarmDetails ? "Hide farm details" : "Farm details — acres, storage, cash flow"}
          </button>
          {showFarmDetails && (<>
          <div className="mt-4 grid grid-cols-2 gap-3">
            {field("Acres", "acres")}
            {field("Yield (bu/acre)", "yieldBu")}
            {field("Or total bushels", "bushels")}
            {field("Storage (bu)", "storage")}
            {field("Cash needed ($)", "cashNeeded")}
            {field("Cash needed by", "cashBy", "date")}
            {field("Breakeven ($/bu)", "breakeven")}
            {field("Already sold (%)", "percentSold")}
            {field("Target cash ($/bu)", "targetCash")}
            {field("Target basis ($/bu)", "targetBasis")}
          </div>
          </>)}
          <label className="mt-4 block text-sm">
            <span className="font-semibold text-field-900">Risk tolerance</span>
            <select value={risk} onChange={(e) => setRisk(e.target.value as RiskTolerance)}
              className="mt-1.5 w-full rounded-lg border border-field-900/30 bg-field-50 px-3 py-2.5 font-medium text-ink shadow-sm outline-none focus:border-field-700 focus:ring-2 focus:ring-field-200">
              <option value="low">Low — prefer certainty</option>
              <option value="medium">Medium</option>
              <option value="high">High — can wait for price</option>
            </select>
          </label>
          <div className="mt-5 flex flex-wrap items-center gap-3">
            <button onClick={() => { localStorage.setItem("grainbids-advisor-plan-v1", JSON.stringify({ crop, currency, form, risk })); setSavedNote("Saved in this browser."); }} className="rounded-full bg-wheat px-5 py-2.5 text-sm font-bold text-field-900 shadow-card ring-1 ring-brass">Save plan</button>
            <button onClick={() => window.print()} className="rounded-full border border-field-800/40 bg-cream px-5 py-2.5 text-sm font-bold text-field-900">Print plan</button>
            {savedNote ? <span className="text-sm font-medium text-field-900/80">{savedNote}</span> : null}
          </div>
        </div>

        <div className="gb-card border-field-900/25 p-5">
          <h2 className="text-xl font-semibold text-field-900">Plan summary</h2>
          {liveState === "loading" && <p className="mt-4 text-sm text-field-800/80">Loading today&apos;s {crop} bids…</p>}
          {liveState === "failed" && (
            <p className="mt-4 text-sm text-field-800/80">No fresh {crop} bids loaded — guidance is not invented without live prices.</p>
          )}
          {live && plan && (
            <div className="mt-4 space-y-3 text-sm leading-6 text-field-900/85">
              <p>
                Best cash today: <strong className="font-semibold tabular-nums text-field-900">${live.bestCashPerBu?.toFixed(2)}/bu{live.currency ? ` ${live.currency}` : ""}</strong>
                {live.bestCashLabel ? ` — ${live.bestCashLabel}` : ""}
                {live.asOf ? ` (${live.asOf})` : ""}
              </p>
              {plan.totalBushels !== null && (
                <p>Total {plan.totalBushels.toLocaleString()} bu · unsold {plan.unsoldBushels?.toLocaleString()} bu
                  {plan.storageShortfallBu ? ` · ${plan.storageShortfallBu.toLocaleString()} bu over storage` : ""}</p>
              )}
              <p className="text-base font-semibold capitalize text-field-900">Guidance: {plan.guidance.replace("-", " ")}</p>
              <button onClick={() => setShowPlanDetails(!showPlanDetails)} aria-expanded={showPlanDetails}
                className="font-bold text-field-800 underline decoration-wheat decoration-2 underline-offset-4">
                {showPlanDetails ? "Hide reasons" : "Why this guidance"}
              </button>
              {showPlanDetails && (
                <ul className="list-disc space-y-1 pl-5">
                  {plan.guidanceReasons.map((r) => <li key={r}>{r}</li>)}
                </ul>
              )}
              {plan.tranches.length > 0 && (
                <table className="w-full text-left">
                  <thead><tr className="text-left text-xs font-bold uppercase tracking-[0.12em] text-field-800"><th className="py-2">Tranche</th><th>Share</th><th>Bushels</th><th>Trigger</th></tr></thead>
                  <tbody>
                    {plan.tranches.map((t) => (
                      <tr key={t.label} className="border-t border-field-900/20 font-medium">
                        <td className="py-2">{t.label}</td><td>{t.percent}%</td>
                        <td>{t.bushels.toLocaleString()}</td><td>{t.trigger}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              <p className="font-medium text-field-900/80">
                {live.bidCount ? `${live.bidCount} ${live.currency} bids checked. ` : ""}
                Based on your numbers and today&apos;s public bids. Confirm price and delivery
                with the buyer before selling.
              </p>
              <div className="flex flex-wrap gap-3">
                <Link href="/best-bids" className="font-bold text-field-800 underline decoration-wheat decoration-2 underline-offset-4">Find best bids</Link>
                <Link href={inputs.targetCashPerBu ? `/alerts?target=${inputs.targetCashPerBu}` : "/alerts"} className="font-bold text-field-800 underline decoration-wheat decoration-2 underline-offset-4">Set alert for my target</Link>
                <Link href="/pricing" className="font-bold text-field-800 underline decoration-wheat decoration-2 underline-offset-4">Advisor pricing</Link>
              </div>
            </div>
          )}
        </div>
      </section>
      <AdvisorSignals crop={crop} currency={currency} />
    </main>
  );
}
