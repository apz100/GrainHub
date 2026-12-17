// Renders one stored daily market report — the same content the
// daily newsletter draft carries — from the structured API fields.
// No numbers are invented: a section with no data says so plainly,
// and the "Data as of" line is dropped entirely when the report
// carries no date (same rule as the report text).

import { formatReportDate } from "./dates";
import type {
  BestBidsSection,
  DailyReport,
  FuturesItem,
  RegionalItem,
  TopBidRow,
} from "./report";

function formatSettle(
  value: number | null | undefined,
  unit?: string | null,
): string {
  // Settlements arrive in cents/bushel; display $/bu (Adam, 2026-12-16).
  if (value == null || Number.isNaN(value)) return "-";
  if (unit === "$/short ton") return `$${value.toFixed(2)}/short ton`;
  if (unit === "cents/pound") return `$${(value / 100).toFixed(2)}/lb`;
  return `$${(value / 100).toFixed(2)}/bu`;
}

function formatCash(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "-";
  return `$${value.toFixed(2)}/bu`;
}

function formatRegionalPrice(item: RegionalItem): string {
  if (item.price == null || Number.isNaN(item.price)) return "-";
  const unit = item.unit === "mt" ? "/MT" : "/bu";
  return `$${item.price.toFixed(2)}${unit}`;
}

function formatBasis(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "-";
  return value.toFixed(2);
}

function kindLabel(kind: string | null | undefined): string {
  if (kind === "trade") return "Trade";
  return "Regional avg";
}

function bidLabel(row: TopBidRow): string {
  const company = (row.company_name ?? "").trim();
  const location = (row.location ?? "").trim();
  if (company && location && company.toLowerCase() !== location.toLowerCase()) {
    return `${company} — ${location}`;
  }
  return company || location || "Unlabelled market";
}

function periodLabel(row: TopBidRow): string {
  const delivery = (row.delivery_label ?? "").trim();
  const futures = (row.futures_month ?? "").trim();
  if (delivery && futures) return `${delivery} delivery / ${futures} futures`;
  if (delivery) return `${delivery} delivery`;
  if (futures) return `${futures} futures`;
  return "Delivery / futures month not listed";
}

function FuturesSectionView({ items }: { items: FuturesItem[] }) {
  return (
    <section className="mt-8 rounded-lg border border-black/10 bg-white/65 p-5 backdrop-blur">
      <h2 className="text-lg font-semibold">Futures settlements</h2>
      <div className="mt-4 overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-black/10 text-xs uppercase tracking-wide text-black/50">
              <th className="px-2 py-2">Commodity</th>
              <th className="px-2 py-2">Contract</th>
              <th className="px-2 py-2 text-right">Settle</th>
              <th className="px-2 py-2">Exchange</th>
              <th className="px-2 py-2">As of</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item, idx) => (
              <tr
                key={`${item.symbol ?? item.commodity}-${idx}`}
                className="border-b border-black/5"
              >
                <td className="px-2 py-2">{item.commodity ?? "-"}</td>
                <td className="px-2 py-2">{item.contract_month ?? "-"}</td>
                <td className="px-2 py-2 text-right font-semibold">
                  {formatSettle(item.settle, item.unit)}
                </td>
                <td className="px-2 py-2">{item.exchange ?? "-"}</td>
                <td className="px-2 py-2">{formatReportDate(item.as_of) || "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function RegionalSectionView({ items }: { items: RegionalItem[] }) {
  return (
    <section className="mt-8 rounded-lg border border-black/10 bg-white/65 p-5 backdrop-blur">
      <h2 className="text-lg font-semibold">Regional prices</h2>
      <div className="mt-4 overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-black/10 text-xs uppercase tracking-wide text-black/50">
              <th className="px-2 py-2">Region</th>
              <th className="px-2 py-2">Commodity</th>
              <th className="px-2 py-2">Kind</th>
              <th className="px-2 py-2 text-right">Price</th>
              <th className="px-2 py-2">Currency</th>
              <th className="px-2 py-2">Source</th>
              <th className="px-2 py-2">As of</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item, idx) => (
              <tr
                key={`${item.region}-${item.commodity_name}-${idx}`}
                className="border-b border-black/5"
              >
                <td className="px-2 py-2">{item.region ?? "-"}</td>
                <td className="px-2 py-2">{item.commodity_name ?? "-"}</td>
                <td className="px-2 py-2">{kindLabel(item.price_kind)}</td>
                <td className="px-2 py-2 text-right font-semibold">
                  {formatRegionalPrice(item)}
                </td>
                <td className="px-2 py-2">{item.currency ?? "-"}</td>
                <td className="px-2 py-2">{item.source ?? "-"}</td>
                <td className="px-2 py-2">{formatReportDate(item.as_of) || "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function BestBidsSectionView({ section }: { section: BestBidsSection }) {
  const rows = section.top_bids ?? [];
  return (
    <section className="mt-8 rounded-lg border border-black/10 bg-white/65 p-5 backdrop-blur">
      <h2 className="text-lg font-semibold">{section.commodity ?? "Best bids"}</h2>
      {section.market_count != null ? (
        <p className="mt-1 text-sm text-black/65">
          Listed markets: {section.market_count}
          {section.median_cash_price_bu != null
            ? ` · median ${formatCash(section.median_cash_price_bu)}`
            : ""}
          {section.cash_spread_bu != null
            ? ` · range ${formatCash(section.cash_spread_bu)}`
            : ""}
          {section.average_basis != null
            ? ` · avg basis ${formatBasis(section.average_basis)}`
            : ""}
        </p>
      ) : null}
      {rows.length === 0 ? (
        <p className="mt-4 text-sm text-black/55">
          No current bids were available for {section.commodity ?? "this commodity"} in
          this report.
        </p>
      ) : (
        <ul className="mt-4 space-y-3 text-sm">
          {rows.map((row, idx) => (
            <li key={`${bidLabel(row)}-${idx}`} className="border-b border-black/5 pb-3">
              <span className="font-semibold">{bidLabel(row)}</span>
              {" — "}
              {formatCash(row.cash_price_bu)}
              {` · basis ${formatBasis(row.basis)} · ${periodLabel(row)}`}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function ReportView({ report }: { report: DailyReport }) {
  const asOf = formatReportDate(report.data_as_of);
  const generated = report.generated_at
    ? formatReportDate(report.generated_at.slice(0, 10))
    : "";
  const futuresItems = report.futures?.items ?? [];
  const regionalItems = report.regional?.items ?? [];
  const bidSections = report.best_bids?.sections ?? [];
  return (
    <>
      <h1 className="mt-1 font-[family-name:var(--font-serif)] text-4xl leading-tight">
        {report.subject ?? "Daily Market Report"}
      </h1>
      {asOf || generated ? (
        <p className="mt-2 text-sm text-black/65">
          {asOf ? `Data as of: ${asOf}` : ""}
          {asOf && generated ? " · " : ""}
          {generated ? `Generated ${generated}` : ""}
        </p>
      ) : null}
      {report.futures?.empty_reason ? (
        <p className="mt-4 text-sm text-black/55">{report.futures.empty_reason}</p>
      ) : null}

      {futuresItems.length > 0 ? (
        <FuturesSectionView items={futuresItems} />
      ) : (
        <section className="mt-8 rounded-lg border border-black/10 bg-white/65 p-5 backdrop-blur">
          <h2 className="text-lg font-semibold">Futures settlements</h2>
          <p className="mt-2 text-sm text-black/55">
            No futures settlements were available for this report.
          </p>
        </section>
      )}

      {regionalItems.length > 0 ? (
        <RegionalSectionView items={regionalItems} />
      ) : (
        <section className="mt-8 rounded-lg border border-black/10 bg-white/65 p-5 backdrop-blur">
          <h2 className="text-lg font-semibold">Regional prices</h2>
          <p className="mt-2 text-sm text-black/55">
            No regional prices were available for this report.
          </p>
        </section>
      )}

      {bidSections.length > 0 ? (
        bidSections.map((section, idx) => (
          <div key={`${section.commodity ?? "bids"}-${idx}`}>
            <BestBidsSectionView section={section} />
          </div>
        ))
      ) : (
        <section className="mt-8 rounded-lg border border-black/10 bg-white/65 p-5 backdrop-blur">
          <h2 className="text-lg font-semibold">Best bids</h2>
          <p className="mt-2 text-sm text-black/55">
            No best bids were available for this report.
          </p>
        </section>
      )}
    </>
  );
}
