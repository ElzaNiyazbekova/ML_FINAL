import type { RecordItem } from "./records";

export type Group = { label: string; rows: RecordItem[] };

export function groups(
  rows: RecordItem[],
  key: (r: RecordItem) => string,
): Group[] {
  const byKey = new Map<string, Group>();
  for (const row of rows) {
    const label = key(row).trim() || "Unbranded";
    const id = label.toLowerCase();
    if (!byKey.has(id)) byKey.set(id, { label, rows: [] });
    byKey.get(id)!.rows.push(row);
  }
  return [...byKey.values()].sort(
    (a, b) => b.rows.length - a.rows.length || a.label.localeCompare(b.label),
  );
}

// Calendar days in the same local timezone as History, including DST changes.
function day(date: Date) {
  return (
    Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 86400000
  );
}
export function analytics(
  rows: RecordItem[],
  days: number,
  version: string,
  now = new Date(),
  locale = "en-US",
) {
  const today = day(now);
  const filtered = rows.filter((row) => {
    const age = today - day(new Date(row.created));
    return (
      (!days || age < days) && age >= 0 && (!version || row.version === version)
    );
  });
  const start = days
    ? today - days + 1
    : filtered.reduce(
        (min, r) => Math.min(min, day(new Date(r.created))),
        today,
      );
  const span = today - start + 1;
  const step = Math.ceil(span / 15);
  const format = (n: number) =>
    locale === "kk-KZ"
      ? new Date(n * 86400000).toLocaleDateString("kk-KZ", {
          timeZone: "UTC",
          month: "2-digit",
          day: "2-digit",
          year: span > 365 ? "numeric" : undefined,
        })
      : new Date(n * 86400000).toLocaleDateString(locale, {
          month: "short",
          day: "numeric",
          timeZone: "UTC",
          year: span > 365 ? "numeric" : undefined,
        });
  const activity: Group[] = [];
  for (let d = start; d <= today; d += step) {
    const end = Math.min(d + step - 1, today);
    activity.push({
      label: format(d) + (end === d ? "" : " – " + format(end)),
      rows: [],
    });
  }
  for (const row of filtered)
    activity[Math.floor((day(new Date(row.created)) - start) / step)].rows.push(
      row,
    );
  const verdicts = groups(filtered, (r) => r.verdict);
  verdicts.sort(
    (a, b) => Number(b.label === "Worth it") - Number(a.label === "Worth it"),
  );
  return {
    filtered,
    activity,
    verdicts,
    categories: groups(filtered, (r) =>
      r.product.functional_category.replaceAll("_", " "),
    ),
    brands: groups(filtered, (r) => r.product.brand),
  };
}
