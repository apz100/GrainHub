"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import {
  dailyMedianSeries,
  technicalSignal,
  type DailyPoint,
} from "./advisor-technicals";

const STATE_LABEL: Record<string, string> = {
  "sell-window": "Sell window",
  watch: "Watch",
  "hold-off": "Hold off",
  "not-enough-history": "Not enough history",
};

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
 * Sell-signal dashboard: AgChieve-style charting (trend, moving
 * averages, support/resistance, two-day reversal) over the real
 * captured median bid. Rules-based, labelled, never a forecast.
 * History is BidsPro/Advisor-gated on the API; a 402 says so plainly.
 */
export default function AdvisorSignals({ crop, currency }: {
  crop: string; currency: "CAD" | "USD";
}) {
  const [series, setSeries] = useState<DailyPoint[] | null>(null);
  const [state, setState] = useState<"loading" | "ok" | "gated" | "failed">("loading");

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

  return (
    <section className="mt-6 rounded-2xl border border-field-900/10 bg-white p-5">
      <p className="text-xs font-bold uppercase tracking-widest text-field-700">
        Sell signal · charting, rules-based
      </p>
      <h2 className="mt-1 text-xl font-bold">
        {crop} ({currency}) — {signal ? STATE_LABEL[signal.state] : "…"}
      </h2>
      {state === "loading" && <p className="mt-3 text-sm">Loading captured bid history…</p>}
      {state === "gated" && (
        <p className="mt-3 text-sm">
          Chart history and sell signals are part of BidsPro / Advisor.{" "}
          <Link href="/pricing" className="font-semibold underline">See pricing</Link>
        </p>
      )}
      {state === "failed" && (
        <p className="mt-3 text-sm">Bid history did not load — no signal invented without it.</p>
      )}
      {state === "ok" && series && signal && (
        <div className="mt-3 space-y-3 text-sm">
          {series.length >= 2 && (
            <Chart series={series} support={signal.support} resistance={signal.resistance} />
          )}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div><p className="text-field-900/60">Median bid</p>
              <p className="font-bold">{signal.latest !== null ? `$${signal.latest.toFixed(2)}/bu` : "—"}</p></div>
            <div><p className="text-field-900/60">5-day / 20-day avg</p>
              <p className="font-bold">
                {signal.maShort !== null ? `$${signal.maShort.toFixed(2)}` : "—"} /{" "}
                {signal.maLong !== null ? `$${signal.maLong.toFixed(2)}` : "—"}</p></div>
            <div><p className="text-field-900/60">Support / resistance</p>
              <p className="font-bold">
                {signal.support !== null ? `$${signal.support.toFixed(2)}` : "—"} /{" "}
                {signal.resistance !== null ? `$${signal.resistance.toFixed(2)}` : "—"}</p></div>
            <div><p className="text-field-900/60">Range position</p>
              <p className="font-bold">
                {signal.rangePositionPct !== null ? `${Math.round(signal.rangePositionPct)}%` : "—"}</p></div>
          </div>
          <ul className="list-disc space-y-1 pl-5">
            {signal.reasons.map((r) => <li key={r}>{r}</li>)}
          </ul>
          <p className="text-field-900/60">
            Median of captured {currency} {crop.toLowerCase()} cash bids per day,{" "}
            {signal.days} captured days to {signal.latestDate ?? "—"}. Chart rules only —
            not a forecast, not financial advice, no price is guaranteed.
          </p>
        </div>
      )}
    </section>
  );
}
