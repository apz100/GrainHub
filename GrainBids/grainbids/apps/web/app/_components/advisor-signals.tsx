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
          stroke="#c79a00" strokeWidth="1.75" strokeDasharray="6 4" />
      )}
      {support !== null && (
        <line x1={pad} x2={w - pad} y1={y(support)} y2={y(support)}
          stroke="#256b3a" strokeWidth="1.75" strokeDasharray="6 4" />
      )}
      <polyline points={line} fill="none" stroke="#123524" strokeWidth="3.5" strokeLinejoin="round" strokeLinecap="round" />
      <polyline points={maLine} fill="none" stroke="#c79a00" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
      <text x={pad} y={14} fontSize="13" fontWeight="600" fill="#1d5c33" fontFamily="inherit">
        Median bid ${max.toFixed(2)} high · ${min.toFixed(2)} low
      </text>
      <text x={pad} y={h - 6} fontSize="13" fontWeight="600" fill="#1d5c33" fontFamily="inherit">{series[0]?.date}</text>
      <text x={w - pad} y={h - 6} fontSize="13" fontWeight="600" fill="#1d5c33" fontFamily="inherit" textAnchor="end">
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

  const change = signal?.change60dPct ?? null;

  return (
    <section className="mt-6 overflow-hidden rounded-2xl border border-field-900/25 bg-cream shadow-lift">
      <div className="border-b-4 border-wheat bg-field-900 px-5 py-4">
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">
          Incremental selling · Risk-averse
        </p>
      </div>
      <div className="p-5">
      <div className="mt-4 flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-field-800">{crop} · {currency}</p>
          <h2 className="mt-2 font-serif text-3xl leading-tight tracking-tight text-field-900 sm:text-4xl">
            {signal ? STATE_LABEL[signal.state] : "…"}
          </h2>
        </div>
        {state === "ok" && signal?.latest != null && (
          <div className="text-right">
            <p className="text-xs font-bold uppercase tracking-[0.14em] text-field-800">Median bid</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-field-900">
              ${signal.latest.toFixed(2)}<span className="text-sm font-bold text-field-900/75">/bu</span>
            </p>
            {change !== null && (
              <p className={`mt-2 inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-bold tabular-nums ${change >= 0 ? "border-field-600/50 bg-field-50 text-field-800" : "border-brass/60 bg-wheat/15 text-field-900"}`}>
                <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${change >= 0 ? "bg-field-600" : "bg-brass"}`} />
                {change >= 0 ? "+" : ""}{change.toFixed(1)}% · 60 days
              </p>
            )}
          </div>
        )}
      </div>

      {state === "loading" && <p className="mt-5 text-sm text-field-800/80">Loading captured bid history…</p>}
      {state === "gated" && (
        <p className="mt-4 max-w-xl text-sm leading-6 text-field-800/80">
          Chart history and incremental-selling signals are part of BidsPro / Advisor.{" "}
          <Link href="/pricing" className="font-bold text-field-800 underline decoration-wheat decoration-2 underline-offset-4">See pricing</Link>
        </p>
      )}
      {state === "failed" && (
        <p className="mt-4 text-sm leading-6 text-field-800/80">Bid history did not load — no signal invented without it.</p>
      )}

      {state === "ok" && series && signal && (
        <div className="mt-4">
          <p className="max-w-xl text-sm leading-6 text-field-900/85">{signal.plan.summary}</p>

          {signal.plan.targetLadder.length > 0 && (
            <ul className="mt-4 space-y-2">
              {signal.plan.sellNowPctOfUnsold > 0 && signal.latest !== null && (
                <li className="flex items-center justify-between gap-4 rounded-xl border-l-4 border-wheat bg-field-900 px-4 py-3.5 text-cream shadow-card">
                  <div className="min-w-0">
                    <p className="text-sm font-semibold">Next tranche now</p>
                    <p className="mt-0.5 text-xs font-semibold text-field-200">{signal.plan.sellNowPctOfUnsold}% of unsold</p>
                  </div>
                  <p className="shrink-0 text-lg font-semibold tabular-nums text-wheat">
                    ${signal.latest.toFixed(2)}<span className="text-xs font-bold text-field-200">/bu</span>
                  </p>
                </li>
              )}
              {signal.plan.targetLadder.map((r) => (
                <li key={r.pctAboveCurrent} className="flex items-center justify-between gap-4 rounded-xl border border-field-900/20 border-l-4 border-l-field-600 bg-field-50 px-4 py-3.5">
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-field-900">Target +{r.pctAboveCurrent}%</p>
                    <p className="mt-0.5 text-xs font-semibold text-field-900/75">{r.tranchePctOfUnsold}% of unsold</p>
                  </div>
                  <div className="flex shrink-0 items-center gap-3">
                    <p className="text-base font-semibold tabular-nums text-field-900">
                      ${r.pricePerBu.toFixed(2)}<span className="text-xs font-bold text-field-900/75">/bu</span>
                    </p>
                    <Link href={`/alerts?target=${r.pricePerBu}`}
                      className="rounded-full bg-wheat px-4 py-2 text-sm font-bold text-field-900 shadow-card ring-1 ring-brass">
                      Alert
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          )}

          <div className="mt-5 border-t-2 border-field-900/20 pt-4">
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-lg font-semibold text-field-900">Your crop position</h3>
              <button onClick={() => setShowPositionForm(!showPositionForm)}
                aria-expanded={showPositionForm}
                className="shrink-0 rounded-full border border-field-800/40 bg-cream px-4 py-2 text-sm font-bold text-field-900 shadow-sm">
                {showPositionForm ? "Done" : position ? "Edit" : "Enter tonnes"}
              </button>
            </div>
            {position && !showPositionForm ? (
              <>
                <div className="mt-3 grid grid-cols-3 gap-3 text-sm [&>div]:rounded-xl [&>div]:border [&>div]:border-field-900/20 [&>div]:bg-field-50 [&>div]:p-3">
                  <div>
                    <p className="text-xl font-semibold tabular-nums text-field-900">{position.pctSold.toFixed(0)}%</p>
                    <p className="mt-1 text-[11px] font-bold uppercase tracking-wide text-field-900/75">sold</p>
                  </div>
                  <div>
                    <p className="text-xl font-semibold tabular-nums text-field-900">{position.unsoldTonnes.toLocaleString()}</p>
                    <p className="mt-1 text-[11px] font-bold uppercase tracking-wide text-field-900/75">MT unsold</p>
                  </div>
                  <div>
                    <p className="text-xl font-semibold tabular-nums text-field-900">
                      {math?.blendedAvgIfAllFillPerBu != null ? `$${math.blendedAvgIfAllFillPerBu.toFixed(2)}` : "—"}
                    </p>
                    <p className="mt-1 text-[11px] font-bold uppercase tracking-wide text-field-900/75">blended $/bu if targets fill</p>
                  </div>
                </div>
                {position.oversold && <p className="mt-3 text-sm font-semibold">Sales exceed projected crop.</p>}
              </>
            ) : !showPositionForm ? (
              <p className="mt-3 text-sm leading-6 text-field-800/80">Add projected crop + sales made to size each tranche in tonnes.</p>
            ) : null}
            {showPositionForm && (
              <div className="mt-2">
                <p className="text-xs font-medium text-field-900/75">Saved in this browser only.</p>
                <label className="mt-4 block">
                  <span className="text-sm font-semibold text-field-900">Total projected crop (tonnes)</span>
                  <input type="number" inputMode="decimal" value={projectedTonnes}
                    onChange={(e) => setProjectedTonnes(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-field-900/30 bg-field-50 px-3.5 py-3 text-sm tabular-nums text-ink shadow-sm outline-none transition focus:border-field-700 focus:ring-2 focus:ring-field-200 sm:max-w-xs" />
                </label>
                <p className="mt-4 text-sm font-semibold text-field-900">Sales already made</p>
                {sales.map((row, i) => (
                  <div key={i} className="mt-3 flex flex-wrap items-end gap-3">
                    <label className="block">
                      <span className="text-xs font-bold uppercase tracking-[0.12em] text-field-800">Tonnes sold</span>
                      <input type="number" inputMode="decimal" value={row.tonnes}
                        onChange={(e) => setSales(sales.map((r, j) => j === i ? { ...r, tonnes: e.target.value } : r))}
                        className="mt-1 w-32 rounded-xl border border-field-900/30 bg-field-50 px-3.5 py-3 text-sm tabular-nums text-ink shadow-sm outline-none transition focus:border-field-700 focus:ring-2 focus:ring-field-200" />
                    </label>
                    <label className="block">
                      <span className="text-xs font-bold uppercase tracking-[0.12em] text-field-800">Price ($/bu {currency})</span>
                      <input type="number" inputMode="decimal" value={row.price}
                        onChange={(e) => setSales(sales.map((r, j) => j === i ? { ...r, price: e.target.value } : r))}
                        className="mt-1 w-32 rounded-xl border border-field-900/30 bg-field-50 px-3.5 py-3 text-sm tabular-nums text-ink shadow-sm outline-none transition focus:border-field-700 focus:ring-2 focus:ring-field-200" />
                    </label>
                    {sales.length > 1 && (
                      <button onClick={() => setSales(sales.filter((_, j) => j !== i))}
                        className="rounded-full border border-field-800/40 bg-cream px-4 py-2 text-sm font-bold text-field-900 shadow-sm">Remove</button>
                    )}
                  </div>
                ))}
                <button onClick={() => setSales([...sales, { tonnes: "", price: "" }])}
                  className="mt-4 rounded-full border border-field-800/40 bg-cream px-4 py-2 text-sm font-bold text-field-900 shadow-sm">Add a sale</button>
                {position && (
                  <div className="mt-5 border-t-2 border-field-900/20 pt-4">
                    <p className="text-sm leading-6 text-field-900/85">
                      Sold <strong>{position.soldTonnes.toLocaleString()} MT ({position.pctSold.toFixed(1)}%)</strong>
                      {position.weightedAvgSoldPerBu !== null && <> at avg <strong>${position.weightedAvgSoldPerBu.toFixed(2)}/bu</strong></>}
                      {" "}· unsold <strong>{position.unsoldTonnes.toLocaleString()} MT</strong>
                    </p>
                    {math && math.rows.length > 0 && (
                      <ul className="mt-3 divide-y divide-field-900/20">
                        {math.rows.map((r) => (
                          <li key={r.label} className="flex items-baseline justify-between gap-3 py-2.5 text-sm">
                            <span className="text-field-900/85">{r.label}</span>
                            <span className="shrink-0 tabular-nums"><strong>{Math.round(r.tonnes).toLocaleString()} MT</strong> <span className="font-medium text-field-900/75">at</span> ${r.pricePerBu.toFixed(2)}/bu</span>
                          </li>
                        ))}
                      </ul>
                    )}
                    {math?.blendedAvgIfAllFillPerBu != null && (
                      <p className="mt-3 text-sm text-field-900/85">Blended if all fill: <strong>${math.blendedAvgIfAllFillPerBu.toFixed(2)}/bu</strong>
                        {" "}· {Math.round(math.remainingTonnesAfterPlan).toLocaleString()} MT left after plan.</p>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          <button onClick={() => setShowDetails(!showDetails)} aria-expanded={showDetails}
            className="mt-5 rounded-full border border-field-800/40 bg-cream px-4 py-2 text-sm font-bold text-field-900 shadow-sm">
            {showDetails ? "Hide details" : "Details — chart and reasons"}
          </button>
          {showDetails && (
            <div className="mt-5 border-t-2 border-field-900/20 pt-4">
              {series.length >= 2 && (
                <Chart series={series} support={signal.support} resistance={signal.resistance} />
              )}
              <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 border-t-2 border-field-900/20 pt-4 sm:grid-cols-5">
                {[
                  ["5-day avg", signal.maShort !== null ? `$${signal.maShort.toFixed(2)}` : "—"],
                  ["20-day avg", signal.maLong !== null ? `$${signal.maLong.toFixed(2)}` : "—"],
                  ["Support", signal.support !== null ? `$${signal.support.toFixed(2)}` : "—"],
                  ["Resistance", signal.resistance !== null ? `$${signal.resistance.toFixed(2)}` : "—"],
                  ["20-day move", signal.change20dPct !== null ? `${signal.change20dPct >= 0 ? "+" : ""}${signal.change20dPct.toFixed(1)}%` : "—"],
                ].map(([label, value]) => (
                  <div key={label}>
                    <p className="text-base font-semibold tabular-nums text-field-900">{value}</p>
                    <p className="mt-0.5 text-xs font-semibold text-field-900/75">{label}</p>
                  </div>
                ))}
              </div>
              <ul className="mt-4 list-disc space-y-1.5 pl-5 text-sm leading-6 text-field-900/85 marker:text-field-700">
                {signal.reasons.map((r) => <li key={r}>{r}</li>)}
              </ul>
              <p className="mt-4 text-sm leading-6 text-field-900/80">
                Targets are +5/+10/+15% of today&apos;s median bid — levels to sell into if reached, not a forecast.
                Median of captured {currency} {crop.toLowerCase()} cash bids, {signal.days} days to {signal.latestDate ?? "—"}.
                Rules only — not financial advice, no price guaranteed.
              </p>
            </div>
          )}
        </div>
      )}
      </div>
    </section>
  );
}
