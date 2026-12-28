"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import {
  cropPosition,
  dailyMedianSeries,
  technicalSignal,
  trancheMath,
  type DailyPoint,
} from "./advisor-technicals";

const STATE_LABEL: Record<string, string> = {
  "sell-next-tranche": "Sell next tranche",
  watch: "Watch — targets above market",
  "hold-off": "Hold off — set targets",
  "not-enough-history": "Not enough history",
};

type SaleRow = { tonnes: string; price: string };

function Chart({ series, support, resistance }: {
  series: DailyPoint[]; support: number | null; resistance: number | null;
}) {
  const w = 640, h = 200, pad = 28;
  const values = series.map((p) => p.cashPerBu);
  const min = Math.min(...values, support ?? Infinity);
  const max = Math.max(...values, resistance ?? -Infinity);
  const span = max - min || 1;
  const x = (i: number) => pad + (i / Math.max(1, series.length - 1)) * (w - pad * 2);
  const y = (v: number) => h - pad - ((v - min) / span) * (h - pad * 2);
  const line = series.map((p, i) => `${x(i)},${y(p.cashPerBu)}`).join(" ");
  const ma = series.map((_, i) =>
    i >= 4 ? series.slice(i - 4, i + 1).reduce((s, p) => s + p.cashPerBu, 0) / 5 : null);
  const maLine = ma.map((v, i) => (v === null ? null : `${x(i)},${y(v)}`)).filter(Boolean).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full" role="img"
      aria-label="Median cash bid chart with 5-day average, support and resistance">
      {resistance !== null && (
        <line x1={pad} x2={w - pad} y1={y(resistance)} y2={y(resistance)}
          stroke="#b45309" strokeDasharray="5 4" />
      )}
      {support !== null && (
        <line x1={pad} x2={w - pad} y1={y(support)} y2={y(support)}
          stroke="#6b7280" strokeDasharray="5 4" />
      )}
      <polyline points={line} fill="none" stroke="#123524" strokeWidth="2.5" />
      <polyline points={maLine} fill="none" stroke="#c9a227" strokeWidth="2" />
      <text x={pad} y={14} fontSize="12" fill="#374151">
        Median bid ${max.toFixed(2)} high · ${min.toFixed(2)} low
      </text>
      <text x={pad} y={h - 6} fontSize="12" fill="#374151">{series[0]?.date}</text>
      <text x={w - pad} y={h - 6} fontSize="12" fill="#374151" textAnchor="end">
        {series.at(-1)?.date}
      </text>
    </svg>
  );
}

/**
 * Risk-averse incremental selling: charting over the real captured
 * median bid, next tranche at current prices after a fair run-up,
 * following tranches at targets above current. Farmer enters total
 * projected crop + sales already made (tonnes and $/bu); position is
 * browser-local only, no defaults invented. Rules-based, labelled,
 * never a forecast. History is BidsPro/Advisor-gated on the API.
 */
export default function AdvisorSignals({ crop, currency }: {
  crop: string; currency: "CAD" | "USD";
}) {
  const [series, setSeries] = useState<DailyPoint[] | null>(null);
  const [state, setState] = useState<"loading" | "ok" | "gated" | "failed">("loading");
  const [projectedTonnes, setProjectedTonnes] = useState("");
  const [sales, setSales] = useState<SaleRow[]>([{ tonnes: "", price: "" }]);
  const [showDetails, setShowDetails] = useState(false);
  const [showPositionForm, setShowPositionForm] = useState(false);
  const storageKey = `grainbids-advisor-position-v1-${crop}-${currency}`;

  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) || "null");
      setProjectedTonnes(saved?.projectedTonnes ?? "");
      setSales(Array.isArray(saved?.sales) && saved.sales.length ? saved.sales : [{ tonnes: "", price: "" }]);
    } catch { /* optional */ }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [storageKey]);

  useEffect(() => {
    try { localStorage.setItem(storageKey, JSON.stringify({ projectedTonnes, sales })); } catch { /* optional */ }
  }, [storageKey, projectedTonnes, sales]);

  useEffect(() => {
    let cancelled = false;
    setState("loading");
    fetch(
      `${API_BASE}/api/prices/history?commodity=${encodeURIComponent(crop)}&currency=${currency}&days=180`,
      { cache: "no-store", headers: buildApiHeaders() },
    )
      .then(async (res) => {
        if (res.status === 400 || res.status === 401 || res.status === 402 || res.status === 403) { if (!cancelled) setState("gated"); return; }
        if (!res.ok) throw new Error(String(res.status));
        const payload = await res.json();
        const points = Array.isArray(payload) ? payload : payload.points ?? payload.rows ?? [];
        if (cancelled) return;
        setSeries(dailyMedianSeries(points, currency));
        setState("ok");
      })
      .catch(() => { if (!cancelled) setState("failed"); });
    return () => { cancelled = true; };
  }, [crop, currency]);

  const signal = useMemo(() => (series ? technicalSignal(series) : null), [series]);
  const position = useMemo(
    () => cropPosition(parseFloat(projectedTonnes), sales.map((r) => ({
      tonnes: parseFloat(r.tonnes), pricePerBu: parseFloat(r.price),
    }))),
    [projectedTonnes, sales],
  );
  const math = useMemo(
    () => (position && signal ? trancheMath(position, signal.latest, signal.plan) : null),
    [position, signal],
  );

  return (
    <section className="mt-6 rounded-2xl border border-field-900/10 bg-white p-5">
      <p className="text-xs font-bold uppercase tracking-widest text-field-700">
        Incremental selling · risk-averse, rules-based
      </p>
      <h2 className="mt-1 text-xl font-bold">
        {crop} ({currency}) — {signal ? STATE_LABEL[signal.state] : "…"}
      </h2>
      {state === "loading" && <p className="mt-3 text-sm">Loading captured bid history…</p>}
      {state === "gated" && (
        <p className="mt-3 text-sm">
          Chart history and incremental-selling signals are part of BidsPro / Advisor.{" "}
          <Link href="/pricing" className="font-semibold underline">See pricing</Link>
        </p>
      )}
      {state === "failed" && (
        <p className="mt-3 text-sm">Bid history did not load — no signal invented without it.</p>
      )}
      {state === "ok" && series && signal && (
        <div className="mt-3 space-y-4 text-sm">
          {/* Default view: signal, next tranche, targets, position summary only. */}
          <p className="text-base">
            Median bid <strong>{signal.latest !== null ? `$${signal.latest.toFixed(2)}/bu ${currency}` : "—"}</strong>
            {signal.change60dPct !== null && (
              <span className="text-field-900/60"> · {signal.change60dPct >= 0 ? "+" : ""}{signal.change60dPct.toFixed(1)}% in 60 days</span>
            )}
          </p>
          <div className="rounded-xl bg-field-900/5 p-4">
            <p>{signal.plan.summary}</p>
            {signal.plan.targetLadder.length > 0 && (
              <ul className="mt-3 divide-y divide-field-900/10">
                {signal.plan.sellNowPctOfUnsold > 0 && signal.latest !== null && (
                  <li className="flex items-baseline justify-between gap-3 py-2">
                    <span><strong>Next tranche now</strong> · {signal.plan.sellNowPctOfUnsold}% of unsold</span>
                    <strong>${signal.latest.toFixed(2)}/bu</strong>
                  </li>
                )}
                {signal.plan.targetLadder.map((r) => (
                  <li key={r.pctAboveCurrent} className="flex items-baseline justify-between gap-3 py-2">
                    <span>Target +{r.pctAboveCurrent}% · {r.tranchePctOfUnsold}% of unsold</span>
                    <span className="flex items-baseline gap-3">
                      <strong>${r.pricePerBu.toFixed(2)}/bu</strong>
                      <Link href={`/alerts?target=${r.pricePerBu}`} className="font-semibold underline">Alert</Link>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded-xl border border-field-900/10 p-4">
            <div className="flex items-center justify-between gap-3">
              <p className="font-bold">Your crop position</p>
              <button onClick={() => setShowPositionForm(!showPositionForm)}
                aria-expanded={showPositionForm}
                className="rounded-full border border-field-900/20 px-3 py-1.5 font-semibold">
                {showPositionForm ? "Done" : position ? "Edit" : "Enter tonnes"}
              </button>
            </div>
            {position && !showPositionForm ? (
              <p className="mt-2">
                <strong>{position.pctSold.toFixed(0)}% sold</strong> · {position.unsoldTonnes.toLocaleString()} MT unsold
                {math?.blendedAvgIfAllFillPerBu != null && (
                  <> · blended <strong>${math.blendedAvgIfAllFillPerBu.toFixed(2)}/bu</strong> if targets fill</>
                )}
                {position.oversold && <span className="font-semibold"> — sales exceed projected crop.</span>}
              </p>
            ) : !showPositionForm ? (
              <p className="mt-2 text-field-900/60">Add projected crop + sales made to size each tranche in tonnes.</p>
            ) : null}
            {showPositionForm && (
              <div>
                <p className="mt-1 text-field-900/60">Saved in this browser only.</p>
                <label className="mt-3 block">
                  <span className="font-medium">Total projected crop (tonnes)</span>
                  <input type="number" inputMode="decimal" value={projectedTonnes}
                    onChange={(e) => setProjectedTonnes(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-field-900/15 bg-white px-3 py-2 sm:max-w-xs" />
                </label>
                <p className="mt-4 font-medium">Sales already made</p>
                {sales.map((row, i) => (
                  <div key={i} className="mt-2 flex flex-wrap items-end gap-2">
                    <label className="block">
                      <span className="text-field-900/60">Tonnes sold</span>
                      <input type="number" inputMode="decimal" value={row.tonnes}
                        onChange={(e) => setSales(sales.map((r, j) => j === i ? { ...r, tonnes: e.target.value } : r))}
                        className="mt-1 w-32 rounded-lg border border-field-900/15 bg-white px-3 py-2" />
                    </label>
                    <label className="block">
                      <span className="text-field-900/60">Price ($/bu {currency})</span>
                      <input type="number" inputMode="decimal" value={row.price}
                        onChange={(e) => setSales(sales.map((r, j) => j === i ? { ...r, price: e.target.value } : r))}
                        className="mt-1 w-32 rounded-lg border border-field-900/15 bg-white px-3 py-2" />
                    </label>
                    {sales.length > 1 && (
                      <button onClick={() => setSales(sales.filter((_, j) => j !== i))}
                        className="rounded-full border border-field-900/20 px-3 py-2 font-semibold">Remove</button>
                    )}
                  </div>
                ))}
                <button onClick={() => setSales([...sales, { tonnes: "", price: "" }])}
                  className="mt-3 rounded-full border border-field-900/20 px-3 py-2 font-semibold">Add a sale</button>
                {position && (
                  <div className="mt-4 space-y-2">
                    <p>
                      Sold <strong>{position.soldTonnes.toLocaleString()} MT ({position.pctSold.toFixed(1)}%)</strong>
                      {position.weightedAvgSoldPerBu !== null && <> at avg <strong>${position.weightedAvgSoldPerBu.toFixed(2)}/bu</strong></>}
                      {" "}· unsold <strong>{position.unsoldTonnes.toLocaleString()} MT</strong>
                    </p>
                    {math && math.rows.length > 0 && (
                      <ul className="divide-y divide-field-900/10">
                        {math.rows.map((r) => (
                          <li key={r.label} className="flex justify-between gap-3 py-1.5">
                            <span>{r.label}</span>
                            <span><strong>{Math.round(r.tonnes).toLocaleString()} MT</strong> at ${r.pricePerBu.toFixed(2)}/bu</span>
                          </li>
                        ))}
                      </ul>
                    )}
                    {math?.blendedAvgIfAllFillPerBu != null && (
                      <p>Blended if all fill: <strong>${math.blendedAvgIfAllFillPerBu.toFixed(2)}/bu</strong>
                        {" "}· {Math.round(math.remainingTonnesAfterPlan).toLocaleString()} MT left after plan.</p>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          <button onClick={() => setShowDetails(!showDetails)} aria-expanded={showDetails}
            className="font-semibold underline">
            {showDetails ? "Hide details" : "Details — chart and reasons"}
          </button>
          {showDetails && (
            <div className="space-y-3">
              {series.length >= 2 && (
                <Chart series={series} support={signal.support} resistance={signal.resistance} />
              )}
              <p className="text-field-900/75">
                5-day avg {signal.maShort !== null ? `$${signal.maShort.toFixed(2)}` : "—"} ·
                20-day avg {signal.maLong !== null ? `$${signal.maLong.toFixed(2)}` : "—"} ·
                support {signal.support !== null ? `$${signal.support.toFixed(2)}` : "—"} ·
                resistance {signal.resistance !== null ? `$${signal.resistance.toFixed(2)}` : "—"} ·
                20-day move {signal.change20dPct !== null ? `${signal.change20dPct >= 0 ? "+" : ""}${signal.change20dPct.toFixed(1)}%` : "—"}
              </p>
              <ul className="list-disc space-y-1 pl-5">
                {signal.reasons.map((r) => <li key={r}>{r}</li>)}
              </ul>
              <p className="text-field-900/60">
                Targets are +5/+10/+15% of today&apos;s median bid — levels to sell into if reached, not a forecast.
                Median of captured {currency} {crop.toLowerCase()} cash bids, {signal.days} days to {signal.latestDate ?? "—"}.
                Rules only — not financial advice, no price guaranteed.
              </p>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
