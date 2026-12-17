export const SOURCE_STATUSES = ["live", "stale", "broken", "unknown"] as const;

export type SourceStatus = (typeof SOURCE_STATUSES)[number];
export type SourceHealthSort =
  | "attention"
  | "name"
  | "newest"
  | "oldest"
  | "parse"
  | "failures";

export type SourceHealthRow = {
  id: string;
  name: string;
  url: string | null;
  host: string | null;
  status: SourceStatus;
  lastFetchAt: string | null;
  parseSuccessRate: number | null;
  lastError: string | null;
  consecutiveFailures: number | null;
  note: string | null;
};

export type SourceHealthPayload = {
  rows: SourceHealthRow[];
  generatedAt: string | null;
  note: string | null;
};

export type SourceHealthCounts = Record<SourceStatus, number> & { total: number };

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function cleanText(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const text = value.trim();
  return text ? text : null;
}

function cleanNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim()) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

export function normalizeStatus(value: unknown): SourceStatus {
  const status = cleanText(value)?.toLowerCase();
  return SOURCE_STATUSES.includes(status as SourceStatus)
    ? (status as SourceStatus)
    : "unknown";
}

/**
 * Source URLs are public board addresses, but a stored URL can still carry
 * credentials or a signed query string. Only expose a credential-free
 * origin + path; never pass query strings or fragments to the page.
 */
export function safeSourceUrl(value: unknown): { url: string; host: string } | null {
  const raw = cleanText(value);
  if (!raw) return null;
  try {
    const parsed = new URL(raw);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
    parsed.username = "";
    parsed.password = "";
    parsed.search = "";
    parsed.hash = "";
    return { url: parsed.toString(), host: parsed.hostname.replace(/^www\./, "") };
  } catch {
    return null;
  }
}

/** Keep operational errors useful without echoing obvious secrets. */
export function safeErrorText(value: unknown): string | null {
  const raw = cleanText(value);
  if (!raw) return null;
  const redacted = raw
    .replace(
      /([?&](?:api[_-]?key|access[_-]?token|token|password|secret|authorization)=)[^&\s]+/gi,
      "$1[redacted]",
    )
    .replace(/\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+/gi, "$1 [redacted]")
    .replace(
      /\b(api[_-]?key|access[_-]?token|password|secret)\s*[:=]\s*[^\s,;]+/gi,
      "$1=[redacted]",
    );
  return redacted.length > 900 ? `${redacted.slice(0, 897)}…` : redacted;
}

function normalizeRow(value: unknown, index: number): SourceHealthRow | null {
  if (!isRecord(value)) return null;
  const name =
    cleanText(value.name) ??
    cleanText(value.source_name) ??
    cleanText(value.source_key);
  if (!name) return null;
  const safeUrl = safeSourceUrl(value.url);
  const failures = cleanNumber(value.consecutive_failures);
  return {
    id:
      cleanText(value.source_id) ??
      cleanText(value.id) ??
      cleanText(value.source_key) ??
      `${name}-${index}`,
    name,
    url: safeUrl?.url ?? null,
    host: safeUrl?.host ?? null,
    status: normalizeStatus(value.status),
    lastFetchAt: cleanText(value.last_fetch_at),
    parseSuccessRate: cleanNumber(value.parse_success_rate),
    lastError: safeErrorText(value.last_error),
    consecutiveFailures:
      failures == null ? null : Math.max(0, Math.trunc(failures)),
    note: cleanText(value.note),
  };
}

export function parseSourceHealthPayload(payload: unknown): SourceHealthPayload {
  const rawRows = Array.isArray(payload)
    ? payload
    : isRecord(payload) && Array.isArray(payload.sources)
      ? payload.sources
      : isRecord(payload) && Array.isArray(payload.rows)
        ? payload.rows
        : isRecord(payload) && Array.isArray(payload.items)
          ? payload.items
          : [];
  return {
    rows: rawRows
      .map(normalizeRow)
      .filter((row): row is SourceHealthRow => row !== null),
    generatedAt: isRecord(payload) ? cleanText(payload.generated_at) : null,
    note: isRecord(payload) ? cleanText(payload.note) : null,
  };
}

export function countSourceStatuses(rows: SourceHealthRow[]): SourceHealthCounts {
  const counts: SourceHealthCounts = {
    live: 0,
    stale: 0,
    broken: 0,
    unknown: 0,
    total: rows.length,
  };
  for (const row of rows) counts[row.status] += 1;
  return counts;
}

const ATTENTION_RANK: Record<SourceStatus, number> = {
  broken: 0,
  stale: 1,
  unknown: 2,
  live: 3,
};

function fetchTime(row: SourceHealthRow): number | null {
  if (!row.lastFetchAt) return null;
  const time = Date.parse(row.lastFetchAt);
  return Number.isFinite(time) ? time : null;
}

function compareName(a: SourceHealthRow, b: SourceHealthRow): number {
  return a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
}

export function filterAndSortSources(
  rows: SourceHealthRow[],
  options: {
    query?: string;
    status?: SourceStatus | "all";
    errorsOnly?: boolean;
    sort?: SourceHealthSort;
  } = {},
): SourceHealthRow[] {
  const tokens = (options.query ?? "")
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean);
  const filtered = rows.filter((row) => {
    if (options.status && options.status !== "all" && row.status !== options.status) {
      return false;
    }
    if (options.errorsOnly && !row.lastError && !(row.consecutiveFailures ?? 0)) {
      return false;
    }
    if (!tokens.length) return true;
    const haystack = [row.name, row.host, row.status, row.note, row.lastError]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    return tokens.every((token) => haystack.includes(token));
  });

  return [...filtered].sort((a, b) => {
    switch (options.sort ?? "attention") {
      case "name":
        return compareName(a, b);
      case "newest":
        return (fetchTime(b) ?? -Infinity) - (fetchTime(a) ?? -Infinity) || compareName(a, b);
      case "oldest":
        return (fetchTime(a) ?? Infinity) - (fetchTime(b) ?? Infinity) || compareName(a, b);
      case "parse":
        return (
          (a.parseSuccessRate ?? Infinity) - (b.parseSuccessRate ?? Infinity) ||
          compareName(a, b)
        );
      case "failures":
        return (
          (b.consecutiveFailures ?? -1) - (a.consecutiveFailures ?? -1) ||
          compareName(a, b)
        );
      case "attention":
      default:
        return (
          ATTENTION_RANK[a.status] - ATTENTION_RANK[b.status] ||
          (b.consecutiveFailures ?? -1) - (a.consecutiveFailures ?? -1) ||
          (fetchTime(a) ?? Infinity) - (fetchTime(b) ?? Infinity) ||
          compareName(a, b)
        );
    }
  });
}

export function formatParseRate(value: number | null): string {
  if (value == null || !Number.isFinite(value)) return "—";
  const pct = value <= 1 ? value * 100 : value;
  return `${Math.min(100, Math.max(0, pct)).toFixed(pct % 1 === 0 ? 0 : 1)}%`;
}

export function parseRatePercent(value: number | null): number | null {
  if (value == null || !Number.isFinite(value)) return null;
  const pct = value <= 1 ? value * 100 : value;
  return Math.min(100, Math.max(0, pct));
}

export function formatTorontoDateTime(value: string | null): string {
  if (!value) return "No fetch recorded";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Time not recorded";
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Toronto",
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(date);
}

export function relativeAge(value: string | null, now = new Date()): string {
  if (!value) return "never recorded";
  const then = Date.parse(value);
  if (!Number.isFinite(then)) return "time unknown";
  const diffMs = now.getTime() - then;
  const absMinutes = Math.abs(diffMs) / 60_000;
  if (absMinutes < 1) return diffMs >= 0 ? "just now" : "in under a minute";
  const units: Array<[number, string]> = [
    [60, "minute"],
    [60 * 24, "hour"],
    [60 * 24 * 30, "day"],
    [60 * 24 * 365, "month"],
    [Infinity, "year"],
  ];
  let amount = absMinutes;
  let unit = "minute";
  let divisor = 1;
  for (const [limit, label] of units) {
    if (absMinutes < limit) {
      unit = label;
      amount = absMinutes / divisor;
      break;
    }
    divisor = limit;
  }
  const rounded = Math.max(1, Math.round(amount));
  const label = `${rounded} ${unit}${rounded === 1 ? "" : "s"}`;
  return diffMs >= 0 ? `${label} ago` : `in ${label}`;
}

export function latestFetchAt(rows: SourceHealthRow[]): string | null {
  let latest: { value: string; time: number } | null = null;
  for (const row of rows) {
    const time = fetchTime(row);
    if (row.lastFetchAt && time != null && (!latest || time > latest.time)) {
      latest = { value: row.lastFetchAt, time };
    }
  }
  return latest?.value ?? null;
}
