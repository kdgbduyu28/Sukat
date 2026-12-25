export const LOW_BASE_THRESHOLD = 50;
import { useConfidence } from "../hooks";

/** Survey-research convention: flag results based on too few people. */
export function LowBaseBadge({ n }: { n: number }) {
  if (n >= LOW_BASE_THRESHOLD) return null;
  return (
    <span
      className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900/50 dark:text-amber-200"
      title="Fewer than 50 respondents: treat these numbers as indicative only."
    >
      Low base (n={n})
    </span>
  );
}

/** A real difference or change (at the chosen confidence), with its direction. */
export function SignificantBadge({ value, unit = "" }: { value: number; unit?: string }) {
  const up = value > 0;
  const confidence = useConfidence();
  return (
    <span
      className={`whitespace-nowrap rounded px-1.5 py-0.5 text-xs font-medium ${
        up
          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-200"
          : "bg-orange-100 text-orange-800 dark:bg-orange-900/50 dark:text-orange-200"
      }`}
      title={`Statistically significant at ${confidence}% confidence`}
    >
      {up ? "▲" : "▼"} {up ? "+" : ""}
      {value}
      {unit}
      <span className="sr-only">, significant</span>
    </span>
  );
}
