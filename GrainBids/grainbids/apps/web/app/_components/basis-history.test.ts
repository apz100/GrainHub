import assert from "node:assert/strict";
import { test } from "node:test";
import {
  eligibleBasisRows,
  filterBasisRows,
  groupBasisByCurrency,
  historySeries,
  seasonalSeries,
  type BasisApiRow,
} from "./basis-history";

const rows: BasisApiRow[] = [
  {
    company_name: "Wanstead",
    location: "Wanstead Branch",
    town: "Wyoming",
    commodity_name: "Corn",
    cash_price_bu: 6.61,
    basis: 2.05,
    currency: "CAD",
    delivery_label: "July 2027",
    futures_month: "July 2027",
    quote_date: "2026-12-16",
  },
  {
    company_name: "Kokomo Grain",
    location: "Kokomo Grain - T-L Laf",
    town: "Lafayette",
    commodity_name: "Corn",
    cash_price_bu: 4.63,
    basis: 0.25,
    currency: "USD",
    delivery_label: "February 2027",
    futures_month: "March 2027",
    quote_date: "2026-12-16",
  },
  {
    company_name: "Quebec FOB",
    location: "Quebec FOB",
    commodity_name: "Corn",
    cash_price_bu: 6.89,
    basis: 2.45,
    currency: "CAD",
    price_kind: "regional_average",
  },
  {
    company_name: "Mystery",
    location: "United States",
    commodity_name: "Corn",
    cash_price_bu: 4.5,
    basis: 0.1,
    currency: "USD",
  },
];

test("basis board keeps Company – Town cash bids and separates currencies", () => {
  const eligible = eligibleBasisRows(rows);
  assert.deepEqual(eligible.map((row) => row.label), [
    "Wanstead – Wyoming",
    "Kokomo Grain – Lafayette",
  ]);
  const groups = groupBasisByCurrency(eligible);
  assert.deepEqual(groups.map((group) => [group.currency, group.medianBasis]), [
    ["CAD", 2.05],
    ["USD", 0.25],
  ]);
  assert.equal(filterBasisRows(eligible, { query: "lafayette", delivery: "", sort: "basis" }).length, 1);
});

test("history series are per Company – Town and currency, latest quote per day", () => {
  const points = [
    { ...rows[0], date: "2026-12-15", cash_price_bu: 6.5, basis: 1.95 },
    { ...rows[0], date: "2026-12-16", quote_date: "2026-12-16T08:00:00Z", cash_price_bu: 6.55, basis: 2.0 },
    { ...rows[0], date: "2026-12-16", quote_date: "2026-12-16T15:00:00Z", cash_price_bu: 6.61, basis: 2.05 },
    { ...rows[1], date: "2026-12-16" },
  ];
  const cad = historySeries(points, "basis", "CAD");
  assert.equal(cad.series.length, 1);
  assert.equal(cad.series[0].name, "Wanstead – Wyoming · July 2027");
  assert.deepEqual(cad.series[0].points.map((point) => point.y), [1.95, 2.05]);
  assert.equal(
    historySeries(points, "cash", "USD").series[0].name,
    "Kokomo Grain – Lafayette · February 2027",
  );
});

test("history series never mix delivery months into one line", () => {
  const points = [
    { ...rows[0], date: "2026-12-16", cash_price_bu: 6.61, basis: 2.05 },
    {
      ...rows[0],
      date: "2026-12-16",
      delivery_label: "October 2027",
      futures_month: "December 2027",
      cash_price_bu: 6.8,
      basis: 2.2,
    },
    { ...rows[0], date: "2026-12-17", cash_price_bu: 6.63, basis: 2.07 },
  ];
  const cash = historySeries(points, "cash", "CAD");
  assert.equal(cash.series.length, 2);
  const july = cash.series.find((series) => series.name.endsWith("July 2027"));
  const october = cash.series.find((series) => series.name.endsWith("October 2027"));
  assert.deepEqual(july?.points.map((point) => point.y), [6.61, 6.63]);
  assert.deepEqual(october?.points.map((point) => point.y), [6.8]);
});

test("seasonal series labels currency and keeps missing weeks missing", () => {
  const series = seasonalSeries(
    [
      { week: 1, average_cash_price_bu: 6.1 },
      { week: 3, average_cash_price_bu: 6.3 },
    ],
    "CAD",
  );
  assert.equal(series[0].name, "Seasonal average (CAD)");
  assert.deepEqual(series[0].points.map((point) => point.x), [1, 3]);
});
