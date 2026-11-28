import type { ReactNode } from "react";
import type { LabelFn } from "../hooks";
import type { Verbatim } from "../types";

/**
 * The words of a search worth marking in results: quoted phrases split up,
 * excluded words (-slow) and OR dropped. Each becomes a prefix of up to five
 * letters, a rough stand-in for Postgres' stemming ("charging" → "charg").
 */
export function searchTerms(q: string): string[] {
  return q
    .replace(/"/g, " ")
    .split(/\s+/)
    .filter((word) => word && !word.startsWith("-") && word.toUpperCase() !== "OR")
    .map((word) => word.toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 5))
    .filter((word) => word.length >= 3);
}

/** Text with the search terms wrapped in <mark>, built as React nodes (never as HTML). */
export function highlight(text: string, terms: string[]): ReactNode {
  if (!terms.length) return text;
  const pattern = new RegExp(`\\b(${terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})\\w*`, "gi");
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    parts.push(text.slice(last, match.index));
    parts.push(
      <mark key={match.index} className="rounded bg-amber-200 px-0.5 text-inherit dark:bg-amber-500/40">
        {match[0]}
      </mark>,
    );
    last = match.index! + match[0].length;
  }
  parts.push(text.slice(last));
  return parts;
}

export function npsTone(nps: number): string {
  if (nps >= 9) return "text-emerald-700 dark:text-emerald-400";
  if (nps <= 6) return "text-orange-700 dark:text-orange-400";
  return "muted";
}

/** One comment, with who wrote it and the score they gave. */
export function Quote({ item, terms = [], label }: { item: Verbatim; terms?: string[]; label: LabelFn }) {
  return (
    <figure className="border-l-2 border-slate-200 pl-3 dark:border-zinc-700">
      <blockquote className="text-sm">“{highlight(item.text, terms)}”</blockquote>
      <figcaption className="muted mt-1 text-xs">
        <span className={`font-semibold ${npsTone(item.nps)}`}>Scored {item.nps}</span> · {item.brand_name} driver ·{" "}
        {label("age_bands", item.age_band)} · {label("regions", item.region)} · {label("fuel_types", item.fuel_type)} ·{" "}
        {item.wave}
      </figcaption>
    </figure>
  );
}
