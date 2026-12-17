export type QuoteFilters = {
  export_format: "csv" | "xlsx";
  commodity: string;
  location: string;
  source_name: string;
  captured_date: string;
  trucking_cost_bu: string;
  trucking_cost_mt: string;
};

export type QuoteRun = {
  id: string;
  generated_at: string | null;
  assumptions_json: Record<string, unknown> | null;
  output_file_url: string | null;
  status: string;
};

export const EMPTY_QUOTE_FILTERS: QuoteFilters = {
  export_format: "csv",
  commodity: "",
  location: "",
  source_name: "",
  captured_date: "",
  trucking_cost_bu: "",
  trucking_cost_mt: "",
};

export function buildQuoteParams(filters: QuoteFilters, includeExportFields = true): URLSearchParams {
  const params = new URLSearchParams();
  const entries: Array<[string, string]> = [
    ["commodity", filters.commodity],
    ["location", filters.location],
    ["source_name", filters.source_name],
    ["captured_date", filters.captured_date],
  ];
  if (includeExportFields) {
    entries.unshift(["export_format", filters.export_format]);
    entries.push(
      ["trucking_cost_bu", filters.trucking_cost_bu],
      ["trucking_cost_mt", filters.trucking_cost_mt],
    );
  }
  for (const [key, raw] of entries) {
    const value = raw.trim();
    if (value) params.set(key, value);
  }
  return params;
}

export function validateQuoteFilters(filters: QuoteFilters): string | null {
  const bu = filters.trucking_cost_bu.trim();
  const mt = filters.trucking_cost_mt.trim();
  if (bu && (!Number.isFinite(Number(bu)) || Number(bu) < 0 || Number(bu) > 10)) {
    return "Trucking per bushel must be between $0.00 and $10.00.";
  }
  if (mt && (!Number.isFinite(Number(mt)) || Number(mt) < 0 || Number(mt) > 500)) {
    return "Trucking per metric tonne must be between $0.00 and $500.00.";
  }
  return null;
}

export function quoteSentence(filters: QuoteFilters): string {
  const commodity = filters.commodity.trim() || "every grain";
  const company = filters.source_name.trim();
  const location = filters.location.trim();
  const date = filters.captured_date.trim();
  const trucking: string[] = [];
  if (filters.trucking_cost_bu.trim()) trucking.push(`$${Number(filters.trucking_cost_bu).toFixed(2)}/bu trucking`);
  if (filters.trucking_cost_mt.trim()) trucking.push(`$${Number(filters.trucking_cost_mt).toFixed(2)}/MT trucking`);

  let sentence = `Export standing cash bids for ${commodity}`;
  if (company) sentence += ` from ${company}`;
  if (location) sentence += ` at ${location}`;
  sentence += date ? `, captured ${formatQuoteDate(date, false)}` : ", newest captures first";
  if (trucking.length) sentence += `, less ${trucking.join(" and ")}`;
  return `${sentence}, as ${filters.export_format.toUpperCase()}.`;
}

export function assumptionChips(run: QuoteRun): string[] {
  const a = run.assumptions_json || {};
  const chips: string[] = [];
  const text = (key: string) => (typeof a[key] === "string" && a[key] ? String(a[key]) : "");
  if (text("commodity")) chips.push(text("commodity"));
  if (text("source_name")) chips.push(text("source_name"));
  if (text("location")) chips.push(text("location"));
  if (text("captured_date")) chips.push(`Captured ${formatQuoteDate(text("captured_date"), false)}`);
  if (typeof a.row_count === "number") chips.push(`${a.row_count.toLocaleString("en-CA")} rows`);
  if (text("export_format")) chips.push(text("export_format").toUpperCase());
  if (typeof a.trucking_cost_bu === "number" && a.trucking_cost_bu > 0) {
    chips.push(`Trucking $${a.trucking_cost_bu.toFixed(2)}/bu`);
  }
  if (typeof a.trucking_cost_mt === "number" && a.trucking_cost_mt > 0) {
    chips.push(`Trucking $${a.trucking_cost_mt.toFixed(2)}/MT`);
  }
  return chips.length ? chips : ["All standing cash bids"];
}

export function formatQuoteDate(value: string | null | undefined, withTime = true): string {
  if (!value) return "—";
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
  const parsed = new Date(dateOnly ? `${value}T12:00:00Z` : value);
  if (Number.isNaN(parsed.getTime())) return "—";
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Toronto",
    year: "numeric",
    month: "short",
    day: "numeric",
    ...(withTime ? { hour: "numeric", minute: "2-digit" } : {}),
  }).format(parsed);
}

export function downloadFilename(run: QuoteRun, contentDisposition: string | null): string {
  const match = contentDisposition?.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
  if (match?.[1]) {
    try {
      return decodeURIComponent(match[1]);
    } catch {
      return match[1];
    }
  }
  const format = run.assumptions_json?.export_format === "xlsx" ? "xlsx" : "csv";
  return `grainbids-quotes-${run.id.slice(0, 8)}.${format}`;
}
