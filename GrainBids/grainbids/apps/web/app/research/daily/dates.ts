// Pure date helpers for the daily market report pages.
//
// No imports: this module is deliberately dependency-free so its
// behaviour can be checked without the Next runtime. Dates are
// formatted by splitting the ISO string — never by constructing a
// Date for display — so no timezone can shift the day.

const MONTH_NAMES = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

/** "2026-12-06" is a real calendar date (YYYY-MM-DD, valid month/day). */
export function isValidReportDate(value: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return false;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return false;
  const check = new Date(Date.UTC(year, month - 1, day));
  return (
    check.getUTCFullYear() === year &&
    check.getUTCMonth() === month - 1 &&
    check.getUTCDate() === day
  );
}

/**
 * "2026-12-06" -> "December 6, 2026". Returns "" for a missing
 * value and the input unchanged for anything that is not a
 * YYYY-MM-DD date, so a bad value is visible, never invented.
 */
export function formatReportDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return iso;
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return iso;
  return `${MONTH_NAMES[month - 1]} ${day}, ${match[1]}`;
}
