// Renders one stored daily market report — the same content the
// daily newsletter draft carries — from the structured API fields.
// Cash bids lead (Adam: homepage/report centre on cash prices);
// settlements and regional averages follow. No numbers are
// invented: a section with no data says so plainly, and the
// "Data as of" line is dropped entirely when the report carries
// no date (same rule as the report text).

import { SHOW_FUTURES } from "@/lib/features";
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
  return `${value >= 0 ? "+" : ""}${value.toFixed(2)}`;
}

function kindLabel(kind: string | null | undefined): string {
  if (kind === "trade") return "Trade";
  return "Regional avg";
}

function bidLabel(row: TopBidRow): string {
  const company = (row.company_name ?? "").trim();
  const location = (row.location ?? "").trim();
  if (company && location && company.toLowerCase() !== location.toLowerCase()) {
    return `${company} – ${location}`;
  }
  return company || location || "Unlabelled market";
}

function periodLabel(row: TopBidRow): string {
  const delivery = (row.delivery_label ?? "").trim();
  const futures = (row.futures_month ?? "").trim();
  if (delivery && futures) return `${delivery} delivery | Futures: ${futures}`;
  if (delivery) return `${delivery} delivery`;
  if (futures) return `Futures: ${futures}`;
  return "Delivery / futures month not listed";
}

function SectionHeading({
  eyebrow,
  heading,
  note,
}: {
  eyebrow: string;
  heading: string;
  note?: string;
}) {
  return (
    <div>
      <p className="gb-eyebrow">{eyebrow}</p>
      <h2 className="mt-2 font-serif text-2xl tracking-tight sm:text-4xl">{heading}</h2>
      {note ? <p className="mt-2 max-w-2xl text-sm leading-6 text-ink/65">{note}</p> : null}
    </div>
  );
}

function EmptySection({
  eyebrow,
  heading,
  message,
}: {
  eyebrow: string;
  heading: string;
  message: string;
}) {
  return (
    <section className="mt-10 sm:mt-12">
      <SectionHeading eyebrow={eyebrow} heading={heading} />
      <p className="gb-card mt-5 p-5 text-sm text-ink/55">{message}</p>
    </section>
  );
}

function BestBidsCard({ section }: { section: BestBidsSection }) {
  const rows = section.top_bids ?? [];
  const stats = [
    section.market_count != null ? `${section.market_count} listed markets` : null,
    section.median_cash_price_bu != null
      ? `median ${formatCash(section.median_cash_price_bu)}`
      : null,
    section.cash_spread_bu != null ? `range ${formatCash(section.cash_spread_bu)}` : null,
    section.average_basis != null ? `avg basis ${formatBasis(section.average_basis)}` : null,
  ].filter(Boolean);

  return (
    <article className="gb-card flex h-full flex-col overflow-hidden">
      <header className="bg-field-900 px-5 py-4 text-cream">
        <h3 className="font-serif text-xl tracking-tight">{section.commodity ?? "Best bids"}</h3>
        {stats.length > 0 ? (
          <p className="mt-1 text-xs leading-5 text-cream/70">{stats.join(" · ")}</p>
        ) : null}
      </header>
      {rows.length === 0 ? (
        <p className="p-5 text-sm text-ink/55">
          No current bids were available for {section.commodity ?? "this commodity"} in
          this report.
        </p>
      ) : (
        <ol className="flex-1 divide-y divide-field-900/5">
          {rows.map((row, idx) => (
            <li key={`${bidLabel(row)}-${idx}`} className="flex items-start gap-3 px-5 py-3.5">
              <span
                aria-hidden="true"
                className={`mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                  idx === 0 ? "bg-wheat text-field-900" : "bg-field-50 text-field-700"
                }`}
              >
                {idx + 1}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-semibold text-field-900">
                  {bidLabel(row)}
                </span>
                <span className="mt-0.5 block text-xs leading-5 text-ink/55">
                  {periodLabel(row)}
                </span>
              </span>
              <span className="shrink-0 text-right">
                <span className="block text-sm font-bold tabular-nums">
                  {formatCash(row.cash_price_bu)}
                </span>
                <span
                  className={`mt-0.5 block text-xs tabular-nums ${
                    row.basis != null && row.basis >= 0 ? "text-field-700" : "text-ink/55"
                  }`}
                >
                  basis {formatBasis(row.basis)}
                </span>
              </span>
            </li>
          ))}
        </ol>
      )}
    </article>
  );
}

function FuturesSectionView({ items, note }: { items: FuturesItem[]; note?: string | null }) {
  return (
    <section className="mt-10 sm:mt-12">
      <SectionHeading
        eyebrow="Settlements"
        heading="Prior-day futures settlements"
        note={note ?? undefined}
      />
      <div className="gb-card mt-5 overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-field-900/10 bg-field-50 text-xs uppercase tracking-wide text-ink/50">
              <th className="px-4 py-3">Commodity</th>
              <th className="px-4 py-3">Contract</th>
              <th className="px-4 py-3 text-right">Settle</th>
              <th className="px-4 py-3">Exchange</th>
              <th className="px-4 py-3">As of</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item, idx) => (
              <tr
                key={`${item.symbol ?? item.commodity}-${idx}`}
                className="border-b border-field-900/5 last:border-0"
              >
                <td className="px-4 py-3 font-medium">{item.commodity ?? "-"}</td>
                <td className="px-4 py-3">{item.contract_month ?? "-"}</td>
                <td className="px-4 py-3 text-right font-bold tabular-nums">
                  {formatSettle(item.settle, item.unit)}
                </td>
                <td className="px-4 py-3">{item.exchange ?? "-"}</td>
                <td className="px-4 py-3">{formatReportDate(item.as_of) || "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function RegionalSectionView({ items, note }: { items: RegionalItem[]; note?: string | null }) {
  return (
    <section className="mt-10 sm:mt-12">
      <SectionHeading
        eyebrow="Regional prices"
        heading="Regional averages and trades"
        note={
          note ??
          "Published regional averages and trades — labelled as such, never shown as a company bid."
        }
      />
      <div className="gb-card mt-5 overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-field-900/10 bg-field-50 text-xs uppercase tracking-wide text-ink/50">
              <th className="px-4 py-3">Region</th>
              <th className="px-4 py-3">Commodity</th>
              <th className="px-4 py-3">Kind</th>
              <th className="px-4 py-3 text-right">Price</th>
              <th className="px-4 py-3">Currency</th>
              <th className="px-4 py-3">Source</th>
              <th className="px-4 py-3">As of</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item, idx) => (
              <tr
                key={`${item.region}-${item.commodity_name}-${idx}`}
                className="border-b border-field-900/5 last:border-0"
              >
                <td className="px-4 py-3 font-medium">{item.region ?? "-"}</td>
                <td className="px-4 py-3">{item.commodity_name ?? "-"}</td>
                <td className="px-4 py-3">
                  <span className="inline-flex rounded-full bg-field-50 px-2 py-0.5 text-xs font-medium text-field-700">
                    {kindLabel(item.price_kind)}
                  </span>
                </td>
                <td className="px-4 py-3 text-right font-bold tabular-nums">
                  {formatRegionalPrice(item)}
                </td>
                <td className="px-4 py-3">{item.currency ?? "-"}</td>
                <td className="px-4 py-3">{item.source ?? "-"}</td>
                <td className="px-4 py-3">{formatReportDate(item.as_of) || "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function ReportView({ report }: { report: DailyReport }) {
  const asOf = formatReportDate(report.data_as_of);
  const generated = report.generated_at
    ? formatReportDate(report.generated_at.slice(0, 10))
    : "";
  const futuresItems = SHOW_FUTURES ? (report.futures?.items ?? []) : [];
  const regionalItems = report.regional?.items ?? [];
  const bidSections = report.best_bids?.sections ?? [];
  const bidRowCount = bidSections.reduce(
    (total, section) => total + (section.top_bids?.length ?? 0),
    0,
  );

  const heroStats = [
    bidRowCount > 0 ? `${bidRowCount} top bids listed` : null,
    futuresItems.length > 0 ? `${futuresItems.length} settlements` : null,
    regionalItems.length > 0 ? `${regionalItems.length} regional prices` : null,
  ].filter(Boolean);

  return (
    <>
      <section className="relative mt-4 overflow-hidden rounded-[2rem] bg-field-900 px-5 py-8 text-cream shadow-lift sm:px-8 sm:py-10">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-wheat">
          Daily Briefing
        </p>
        <h1 className="mt-3 max-w-3xl font-serif text-3xl leading-tight tracking-tight sm:text-5xl">
          {report.subject ?? "Daily Market Report"}
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-cream/75 sm:text-base">
          The market, before you start the day — best cash bids first, then
          {SHOW_FUTURES ? "prior-day settlements and " : ""}regional prices.
        </p>
        {asOf || generated || heroStats.length > 0 ? (
          <p className="mt-5 flex flex-wrap gap-x-4 gap-y-1 text-sm text-cream/70">
            {asOf ? <span>Data as of {asOf}</span> : null}
            {generated ? <span>Generated {generated}</span> : null}
            {heroStats.map((stat) => (
              <span key={stat}>{stat}</span>
            ))}
          </p>
        ) : null}
      </section>

      {bidSections.length > 0 ? (
        <section className="mt-10 sm:mt-12">
          <SectionHeading
            eyebrow="Cash bids"
            heading="Best bids on the board"
            note="Real company bids, ranked by cash price, with basis underneath."
          />
          <div className="mt-5 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {bidSections.map((section, idx) => (
              <BestBidsCard key={`${section.commodity ?? "bids"}-${idx}`} section={section} />
            ))}
          </div>
        </section>
      ) : (
        <EmptySection
          eyebrow="Cash bids"
          heading="Best bids on the board"
          message="No best bids were available for this report."
        />
      )}

      {SHOW_FUTURES ? (
        <>
      {futuresItems.length > 0 ? (
        <FuturesSectionView
          items={futuresItems}
          note={report.futures?.delay_label ?? report.futures?.note}
        />
      ) : (
        <EmptySection
          eyebrow="Settlements"
          heading="Prior-day futures settlements"
          message={
            report.futures?.empty_reason ??
            "No futures settlements were available for this report."
          }
        />
      )}

        </>
      ) : null}

      {regionalItems.length > 0 ? (
        <RegionalSectionView items={regionalItems} note={report.regional?.note} />
      ) : (
        <EmptySection
          eyebrow="Regional prices"
          heading="Regional averages and trades"
          message={
            report.regional?.empty_reason ??
            "No regional prices were available for this report."
          }
        />
      )}
    </>
  );
}
