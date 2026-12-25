/**
 * Charts in words. Each chart is one labelled image to a screen reader; the
 * label gives its shape, and the panel's Table button gives every number.
 */
export interface TextSeries {
  name: string;
  points: { wave: string; value: number | null }[];
  unit?: string;
}

/** "Line chart, NPS by month. Arden: 31 in 2024-12, 35 in 2026-11." */
export function trendText(what: string, series: TextSeries[]): string {
  const parts = series.map(({ name, points, unit = "" }) => {
    const known = points.filter((p) => p.value !== null);
    const first = known[0];
    const last = known.at(-1);
    if (!first || !last) return `${name}: no data.`;
    const start = `${name}: ${first.value}${unit} in ${first.wave}`;
    return last === first ? `${start}.` : `${start}, ${last.value}${unit} in ${last.wave}.`;
  });
  return [`${what}.`, ...parts].join(" ");
}

/** "Bar chart, consideration by age. 18–24: 41%. 25–34: 38% (low base)." */
export function barText(what: string, rows: { name: string; value: string }[]): string {
  return [`${what}.`, ...rows.map((r) => `${r.name}: ${r.value}.`)].join(" ");
}
