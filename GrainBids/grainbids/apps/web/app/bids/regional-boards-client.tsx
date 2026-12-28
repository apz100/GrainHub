"use client";

import { useMemo, useState } from "react";

import { displayCurrency, type BidRow } from "../_components/bid-regions";
import {
  companyBoardRows,
  marketLabel,
  sortRegionalBoards,
  type MarketSort,
  type RegionalBoard,
} from "./market-board";

function money(value: number | null | undefined): string {
  return value == null || Number.isNaN(value) ? "—" : `$${value.toFixed(2)}`;
}

function basisText(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "Basis —";
  return `${value >= 0 ? "+" : ""}${value.toFixed(2)} basis`;
}

function Price({ row }: { row: BidRow }) {
  return (
    <span className="text-right">
      <span className="block text-base font-bold tabular-nums leading-tight text-field-900">
        {money(row.cash_price_bu)}
        <span className="ml-1 text-xs font-semibold text-ink/50">
          /bu{displayCurrency(row) ? ` ${displayCurrency(row)}` : ""}
        </span>
      </span>
      <span
        className={`mt-0.5 block text-sm font-semibold tabular-nums ${
          row.basis != null && row.basis >= 0 ? "text-field-700" : "text-ink/55"
        }`}
      >
        {basisText(row.basis)}
      </span>
    </span>
  );
}

/**
 * Regional top bids with Adam's sort options (2026-12-28): Area
 * and Company are separate choices, not nested. Area orders the
 * region cards A–Z; Company shows one flat list by company A–Z
 * with no area grouping. Default keeps the board's existing order.
 */
export default function RegionalBoardsClient({ boards }: { boards: RegionalBoard[] }) {
  const [sort, setSort] = useState<MarketSort>("top");
  const areaBoards = useMemo(() => sortRegionalBoards(boards, sort), [boards, sort]);
  const companyRows = useMemo(
    () => (sort === "company" ? companyBoardRows(boards) : []),
    [boards, sort]
  );

  return (
    <div>
      <div className="mt-4 flex justify-end">
        <label className="flex items-center gap-2">
          <span className="text-sm font-semibold text-field-900">Sort by</span>
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value as MarketSort)}
            className="min-h-[2.75rem] rounded-lg border border-field-900/20 bg-cream px-3 py-2.5 text-base sm:text-sm"
          >
            <option value="top">Top bids</option>
            <option value="area">Area</option>
            <option value="company">Company</option>
          </select>
        </label>
      </div>

      {sort === "company" ? (
        <article className="gb-card mt-4 p-5">
          <ul className="divide-y divide-field-900/5">
            {companyRows.map(({ row, regionLabel, commodityLabel }, idx) => (
              <li
                key={row.id ?? `${marketLabel(row)}-${commodityLabel}-${idx}`}
                className="flex items-center justify-between gap-3 py-2.5"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-field-900">
                    {marketLabel(row)}
                  </p>
                  <p className="mt-0.5 text-xs text-ink/55">
                    {commodityLabel} · {regionLabel}
                  </p>
                </div>
                <Price row={row} />
              </li>
            ))}
          </ul>
        </article>
      ) : (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          {areaBoards.map(({ region, groups }) => (
            <article key={region.id} className="gb-card p-5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="font-serif text-2xl tracking-tight text-field-900">
                  {region.label}
                </h3>
                <p className="text-xs font-medium text-ink/55">{region.states}</p>
              </div>
              <div className="mt-3 space-y-4">
                {groups.map((group) => (
                  <div key={group.key}>
                    <h4 className="text-xs font-semibold uppercase tracking-[0.14em] text-field-700">
                      {group.label} · {group.currency}
                    </h4>
                    <ul className="mt-1 divide-y divide-field-900/5">
                      {group.top.map((row, idx) => (
                        <li
                          key={row.id ?? `${region.id}-${group.key}-${idx}`}
                          className="flex items-center justify-between gap-3 py-2.5"
                        >
                          <p className="min-w-0 truncate text-sm font-semibold text-field-900">
                            <span className="mr-2 inline-flex h-6 w-6 items-center justify-center rounded-full bg-field-50 text-[11px] font-bold tabular-nums text-field-700">
                              {idx + 1}
                            </span>
                            {marketLabel(row)}
                          </p>
                          <Price row={row} />
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
