import assert from "node:assert/strict";
import { test } from "node:test";
import {
  EMPTY_QUOTE_FILTERS,
  assumptionChips,
  buildQuoteParams,
  downloadFilename,
  quoteSentence,
  validateQuoteFilters,
} from "./quotes-helpers";

test("quote params trim blanks and estimate omits export-only fields", () => {
  const filters = {
    ...EMPTY_QUOTE_FILTERS,
    commodity: " Corn ",
    source_name: "Wanstead",
    trucking_cost_bu: "0.18",
  };
  assert.equal(buildQuoteParams(filters).toString(), "export_format=csv&commodity=Corn&source_name=Wanstead&trucking_cost_bu=0.18");
  assert.equal(buildQuoteParams(filters, false).toString(), "commodity=Corn&source_name=Wanstead");
});

test("trucking validation and plain-language sentence", () => {
  assert.equal(validateQuoteFilters({ ...EMPTY_QUOTE_FILTERS, trucking_cost_bu: "-1" }), "Trucking per bushel must be between $0.00 and $10.00.");
  assert.equal(validateQuoteFilters({ ...EMPTY_QUOTE_FILTERS, trucking_cost_mt: "12.5" }), null);
  assert.match(
    quoteSentence({ ...EMPTY_QUOTE_FILTERS, commodity: "Corn", location: "Wyoming", trucking_cost_bu: "0.18" }),
    /standing cash bids for Corn at Wyoming.*\$0\.18\/bu trucking.*CSV/,
  );
});

test("run assumptions become readable chips, never raw JSON", () => {
  const run = {
    id: "12345678-1234-1234-1234-123456789abc",
    generated_at: "2026-12-16T15:00:00Z",
    output_file_url: "/api/quotes/runs/file.xlsx",
    status: "completed",
    assumptions_json: {
      commodity: "Soybeans",
      source_name: "ADM",
      location: "Windsor",
      row_count: 42,
      export_format: "xlsx",
      trucking_cost_bu: 0.2,
    },
  };
  assert.deepEqual(assumptionChips(run), ["Soybeans", "ADM", "Windsor", "42 rows", "XLSX", "Trucking $0.20/bu"]);
  assert.equal(downloadFilename(run, null), "grainbids-quotes-12345678.xlsx");
  assert.equal(downloadFilename(run, 'attachment; filename="quotes_2026.xlsx"'), "quotes_2026.xlsx");
});
