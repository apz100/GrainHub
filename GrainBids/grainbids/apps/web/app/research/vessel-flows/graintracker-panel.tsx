"use client";

import { useEffect, useMemo, useState } from "react";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { eligibleBasisRows, type BasisApiRow } from "../../_components/basis-history";
import {
  basisRowsForCompany,
  calibrateLineup,
  capacityShares,
  commodityEvidenceLabel,
  estimateDraughtTonnes,
  railReceiptScopeLabel,
  type BasisBidRow,
} from "../graintracker";
import {
  COMMODITY_NAMING_SOURCES,
  LINEUP_CALIBRATION_OBSERVATIONS,
  RAIL_RECEIPT_SIGNALS,
  TERMINAL_CAPACITIES,
} from "../graintracker-data";

const TRACKED_COMPANIES = ["P&H", "Superior Elevator", "G3", "Bunge", "Richardson"];
const BASIS_COMMODITIES = ["Corn", "Soybeans", "Wheat"];

function formatCapacity(value: number | null, unit: string | null): string {
  if (value == null || !unit) return "Not published / not verified";
  if (unit === "bushels") return `${value.toLocaleString()} bu`;
  return `${Math.round(value / 1000).toLocaleString()}k t`;
}

function TerminalCapacityPanel() {
  const ports = useMemo(
    () => [...new Set(TERMINAL_CAPACITIES.map((row) => row.port))].sort(),
    [],
  );
  const [port, setPort] = useState("Thunder Bay");
  const rows = capacityShares(TERMINAL_CAPACITIES).filter((row) => row.port === port);
  const known = TERMINAL_CAPACITIES.filter((row) => row.capacity != null).length;

  return (
    <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
      <h2 className="text-lg font-semibold">Terminal capacity and capacity share</h2>
      <p className="mt-1 text-sm text-field-900/65">
        {known} of {TERMINAL_CAPACITIES.length} terminals now have a capacity figure.
        Shares are shown only when every operating terminal at the port has a
        same-unit capacity. Bushels stay bushels — storage volume is not
        converted to tonnes without a named commodity. Capacity share is not
        inventory share: terminals are not assumed equally full.
      </p>
      <label className="mt-4 block max-w-sm text-sm font-medium text-field-900/70">
        Port
        <select
          value={port}
          onChange={(event) => setPort(event.target.value)}
          className="mt-1 block w-full rounded-lg border border-field-900/15 bg-cream px-3 py-2 text-sm text-field-900"
        >
          {ports.map((name) => <option key={name}>{name}</option>)}
        </select>
      </label>
      <div className="mt-4 overflow-x-auto">
        <table className="w-full min-w-[760px] text-left text-sm">
          <thead>
            <tr className="border-b border-field-900/10 text-field-900/55">
              <th className="py-2 pr-3">Terminal</th>
              <th className="py-2 pr-3">Capacity</th>
              <th className="py-2 pr-3">Share of operating port capacity</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2">Source / note</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.port}-${row.company}`} className="border-b border-field-900/5 align-top">
                <td className="py-2 pr-3 font-semibold">{row.company}</td>
                <td className="py-2 pr-3 whitespace-nowrap">{formatCapacity(row.capacity, row.unit)}</td>
                <td className="py-2 pr-3 whitespace-nowrap">
                  {row.sharePercent == null ? "—" : `${row.sharePercent.toFixed(1)}%`}
                </td>
                <td className="py-2 pr-3 capitalize">{row.status.replaceAll("_", " ")}</td>
                <td className="py-2 text-field-900/65">
                  {row.sourceUrl ? (
                    <a href={row.sourceUrl} target="_blank" rel="noreferrer" className="underline">
                      {row.sourceLabel}
                    </a>
                  ) : row.sourceLabel}
                  {row.capacityNote ? <span className="block text-xs">{row.capacityNote}</span> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs leading-relaxed text-field-900/55">
        A blank capacity means no defensible current figure was found, not
        zero. Closed, idle, inactive and unverified terminals are excluded
        from operating denominators. CME regularity capacity, where noted,
        is delivery-certificate capacity and is not substituted for physical
        storage.
      </p>
    </section>
  );
}

function DraughtPanel() {
  const [delta, setDelta] = useState("1.0");
  const [length, setLength] = useState("225");
  const [beam, setBeam] = useState("24");
  const [tpc, setTpc] = useState("");
  const estimate = estimateDraughtTonnes({
    draughtChangeM: Number(delta),
    lengthM: Number(length) || null,
    beamM: Number(beam) || null,
    tonnesPerCm: Number(tpc) || null,
  });
  const fields = [
    ["Draught change (m, + loading / − discharging)", delta, setDelta],
    ["Length (m)", length, setLength],
    ["Beam (m)", beam, setBeam],
    ["Published TPC if known (t/cm)", tpc, setTpc],
  ] as const;

  return (
    <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
      <h2 className="text-lg font-semibold">Draught-tonne estimator</h2>
      <p className="mt-1 text-sm text-field-900/65">
        Vessel tonnes now use draught change × tonnes-per-centimetre when TPC
        is published, or a hull-dimension TPC estimate when it is not. The
        result is a range, because ballast, fuel, trim, water density and
        manually entered AIS draught are not separated.
      </p>
      <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {fields.map(([label, value, setter]) => (
          <label key={label} className="text-sm font-medium text-field-900/70">
            {label}
            <input
              inputMode="decimal"
              value={value}
              onChange={(event) => setter(event.target.value)}
              className="mt-1 block w-full rounded-lg border border-field-900/15 bg-cream px-3 py-2 text-sm text-field-900"
            />
          </label>
        ))}
      </div>
      <div className="mt-4 rounded-xl bg-cream/75 p-4 text-sm">
        <strong className="capitalize">{estimate.direction.replaceAll("_", " ")}:</strong>{" "}
        {estimate.tonnes > 0
          ? `about ${estimate.tonnes.toLocaleString()} t (${estimate.lowTonnes.toLocaleString()}–${estimate.highTonnes.toLocaleString()} t range)`
          : "no tonne estimate from the inputs shown"}
        <span className="block text-field-900/60">{estimate.label}</span>
      </div>
    </section>
  );
}

function CommodityNamingPanel() {
  return (
    <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
      <h2 className="text-lg font-semibold">Naming the commodity</h2>
      <p className="mt-1 text-sm text-field-900/65">
        In the current movement snapshot, no individual vessel commodity is
        named by a source. The wider Dec 9–25 ledger names a commodity on
        only 1 of 63 movements, so verified-grain and very-likely movements
        stay untyped; the commodity chart remains a labelled mix allocation.
      </p>
      <div className="mt-4 grid gap-3 md:grid-cols-2">
        {COMMODITY_NAMING_SOURCES.map((source) => (
          <article key={source.name} className="rounded-xl bg-cream/75 p-4 text-sm">
            <h3 className="font-bold">
              <a href={source.url} target="_blank" rel="noreferrer" className="underline">{source.name}</a>
            </h3>
            <p className="mt-1 text-field-900/65"><strong>Cadence:</strong> {source.cadence}</p>
            <p className="text-field-900/65"><strong>Fields:</strong> {source.fields}</p>
            <p className="text-field-900/65"><strong>Limit:</strong> {source.limitation}</p>
          </article>
        ))}
      </div>
      <ul className="mt-4 list-disc space-y-1 pl-5 text-sm text-field-900/70">
        <li>{commodityEvidenceLabel("named_by_source")} — only with a vessel-specific source.</li>
        <li>{commodityEvidenceLabel("grain_not_typed")} — grain is confirmed, type is not.</li>
        <li>{commodityEvidenceLabel("allocated_mix_estimate")} — never presented as a manifest.</li>
      </ul>
    </section>
  );
}

export function RailReceiptPanel() {
  return (
    <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
      <h2 className="text-lg font-semibold">Receipts feeding the terminals</h2>
      <p className="mt-1 text-sm text-field-900/65">
        CGC terminal receipts and railway destination/unload figures are kept
        at their published geography. They are not allocated to companies,
        because no public source splits rail receipts by receiving terminal
        company.
      </p>
      <div className="mt-4 grid gap-3 md:grid-cols-2">
        {RAIL_RECEIPT_SIGNALS.map((signal) => (
          <article key={signal.label} className="rounded-xl bg-cream/75 p-4 text-sm">
            <div className="font-bold">{signal.label}</div>
            <div className="mt-1 text-xl font-bold">
              {signal.valueKt == null ? "Cars shown in period" : `${signal.valueKt.toLocaleString()}k t`}
            </div>
            <p className="text-field-900/65">{signal.period} · {railReceiptScopeLabel(signal)}</p>
            <p className="text-field-900/65">
              <a href={signal.sourceUrl} target="_blank" rel="noreferrer" className="underline">
                {signal.sourceLabel}
              </a>
            </p>
            <p className="text-xs text-field-900/55">{signal.limitation}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

type BasisState =
  | { status: "loading"; rows: BasisApiRow[] }
  | { status: "ready"; rows: BasisApiRow[] }
  | { status: "failed"; rows: BasisApiRow[] };

function BasisPanel() {
  const [state, setState] = useState<BasisState>({ status: "loading", rows: [] });

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const payloads = await Promise.all(
          BASIS_COMMODITIES.map(async (commodity) => {
            const params = new URLSearchParams({ commodity, latest_per_delivery: "true" });
            const response = await fetch(`${API_BASE}/api/basis/tracker?${params}`, {
              cache: "no-store",
              headers: buildApiHeaders(),
            });
            if (!response.ok) throw new Error(`basis ${response.status}`);
            return (await response.json()) as { ranked?: BasisApiRow[] };
          }),
        );
        if (!cancelled) {
          setState({ status: "ready", rows: payloads.flatMap((payload) => payload.ranked ?? []) });
        }
      } catch {
        if (!cancelled) setState({ status: "failed", rows: [] });
      }
    }
    void load();
    return () => { cancelled = true; };
  }, []);

  const eligible = useMemo(() => eligibleBasisRows(state.rows), [state.rows]);

  return (
    <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
      <h2 className="text-lg font-semibold">Basis, only where we have that company&rsquo;s bids</h2>
      <p className="mt-1 text-sm text-field-900/65">
        Basis is attached only when an actual GrainBids cash-bid row matches
        the terminal company exactly. Regional averages and other companies&rsquo;
        bids are not used as a substitute.
      </p>
      {state.status === "loading" && <p className="mt-4 text-sm text-field-900/65">Checking current company bids…</p>}
      {state.status === "failed" && (
        <p className="mt-4 text-sm text-field-900/65">
          Current bids could not be loaded, so no basis signal is shown.
        </p>
      )}
      {state.status === "ready" && (
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          {TRACKED_COMPANIES.map((company) => {
            const rows = basisRowsForCompany(company, eligible as BasisBidRow[]);
            const shown = rows.slice(0, 3);
            return (
              <article key={company} className="rounded-xl bg-cream/75 p-4 text-sm">
                <h3 className="font-bold">{company}</h3>
                {shown.length === 0 ? (
                  <p className="mt-1 text-field-900/65">No matching company bid in the current basis board — no basis shown.</p>
                ) : (
                  <ul className="mt-2 space-y-2">
                    {shown.map((row, index) => {
                      const boardRow = row as (typeof eligible)[number];
                      return (
                        <li key={`${boardRow.label}-${boardRow.commodity_name}-${index}`}>
                          <strong>{boardRow.label}</strong> · {boardRow.commodity_name ?? boardRow.commodity}
                          <span className="block text-field-900/65">
                            Basis {boardRow.basis != null && boardRow.basis >= 0 ? "+" : ""}
                            {boardRow.basis?.toFixed(2)} {boardRow.currencyLabel}/bu
                            {boardRow.basis_change != null
                              ? ` · change ${boardRow.basis_change >= 0 ? "+" : ""}${boardRow.basis_change.toFixed(2)}`
                              : ""}
                            {boardRow.quote_date ? ` · quoted ${boardRow.quote_date}` : ""}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}

function CalibrationPanel() {
  const summary = calibrateLineup(LINEUP_CALIBRATION_OBSERVATIONS);
  return (
    <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
      <h2 className="text-lg font-semibold">Lineup calibration against CGC draw</h2>
      <p className="mt-1 text-sm text-field-900/65">
        Calibration will compare vessel lineup booked for a region and window
        with actual CGC exports plus domestic shipments in that same window.
        Receipts and stock change stay separate, because receipts replenish
        stocks and domestic shipments are not vessel loadings.
      </p>
      <div className="mt-4 rounded-xl bg-cream/75 p-4 text-sm">
        <strong>{summary.observations} matched windows.</strong> {summary.label}
        <span className="block text-field-900/65">
          Exploratory check, Oct 11–Dec 6: Thunder Bay ledger outbound was
          705k t vs 996k t CGC disposition (71% pooled capture), but four of
          nine weeks had no ledger rows and sampled weeks exceeded CGC
          disposition. Bay &amp; Lakes capture was 16%, reflecting Johnstown-only
          ledger coverage. That measures sampling completeness, not a tonnes
          calibration factor, so no multiplier is applied on this page.
        </span>
      </div>
    </section>
  );
}

export default function GrainTrackerPanel() {
  return (
    <>
      <TerminalCapacityPanel />
      <DraughtPanel />
      <CommodityNamingPanel />
      <RailReceiptPanel />
      <BasisPanel />
      <CalibrationPanel />
    </>
  );
}
