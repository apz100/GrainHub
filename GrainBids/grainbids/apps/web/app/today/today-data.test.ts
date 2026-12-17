import assert from "node:assert/strict";
import { test } from "node:test";
import {
  flattenBestBidGroups,
  formatSettlement,
  isExcludedTodayBasisRow,
  settlementFeedFromPayload,
  topBidPerCommodityCurrency,
} from "./today-data";

test("best-bids groups flatten with group commodity, delivery, currency", () => {
  const rows = flattenBestBidGroups({
    groups: [
      {
        commodity: "Corn",
        delivery_month: "June 2027",
        currency: "CAD",
        bids: [
          {
            company_name: "Wanstead",
            location: "Wyoming",
            cash_price_bu: 6.61,
            basis: 2.05,
          },
        ],
      },
    ],
  });
  assert.equal(rows.length, 1);
  assert.equal(rows[0].commodity_name, "Corn");
  assert.equal(rows[0].delivery_month, "June 2027");
  assert.equal(rows[0].currency, "CAD");
});

test("top bids rank within commodity and currency, never across currencies", () => {
  const rows = topBidPerCommodityCurrency([
    { commodity_name: "Corn", currency: "CAD", cash_price_bu: 6.4 },
    { commodity_name: "Corn", currency: "CAD", cash_price_bu: 6.61 },
    { commodity_name: "Corn", currency: "USD", cash_price_bu: 4.63 },
    { commodity_name: "Soybeans", currency: "CAD", cash_price_bu: 17.32 },
  ]);
  assert.deepEqual(
    rows.map((row) => [row.commodity_name, row.currency, row.cash_price_bu]),
    [
      ["Corn", "CAD", 6.61],
      ["Corn", "USD", 4.63],
      ["Soybeans", "CAD", 17.32],
    ]
  );
});

test("only AMS end-of-day settlements render; scraped quotes are dropped", () => {
  const payload = (feed_status: string) => ({
    feed_status,
    as_of: "2026-12-16",
    commodities: [
      {
        commodity: "Corn",
        exchange: "CBOT",
        unit: "cents/bushel",
        contracts: [
          { contract: "Mar 2027", price: 999, settle: 438, change: 12 },
          { contract: "May 2027", price: 998, settle: 449, change: 11 },
        ],
      },
    ],
  });

  const scraped = settlementFeedFromPayload(payload("scraped"));
  assert.equal(scraped.rows.length, 0);

  const unknown = settlementFeedFromPayload(payload("live"));
  assert.equal(unknown.rows.length, 0);

  const ams = settlementFeedFromPayload(payload("ams_eod"));
  assert.equal(ams.rows.length, 2);
  assert.equal(ams.rows[0].settle, 438);
  assert.equal(formatSettlement(ams.rows[0]), "$4.38/bu");
  assert.equal("change" in ams.rows[0], false);
});

test("Today basis excludes North Gower and average rows", () => {
  assert.equal(isExcludedTodayBasisRow({ location: "North Gower" }), true);
  assert.equal(isExcludedTodayBasisRow({ location: "Quebec FOB" }), true);
  assert.equal(isExcludedTodayBasisRow({ location: "Embrun" }), false);
});
