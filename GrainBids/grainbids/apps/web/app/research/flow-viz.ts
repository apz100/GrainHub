export function groupSum<T>(
  rows: T[],
  key: (row: T) => string,
  value: (row: T) => number,
): { name: string; value: number; count: number }[] {
  const grouped = new Map<string, { name: string; value: number; count: number }>();
  for (const row of rows) {
    const name = key(row);
    const current = grouped.get(name) ?? { name, value: 0, count: 0 };
    current.value += value(row);
    current.count += 1;
    grouped.set(name, current);
  }
  return [...grouped.values()];
}

export function sharePercent(part: number, total: number): number {
  return total > 0 ? (part / total) * 100 : 0;
}

export function lastRange<T>(values: T[], range: number): T[] {
  return range >= values.length ? values : values.slice(values.length - range);
}

export function percentChange(current: number, previous: number): number | null {
  return previous === 0 ? null : ((current - previous) / previous) * 100;
}
