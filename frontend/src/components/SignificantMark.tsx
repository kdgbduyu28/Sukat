/**
 * ▲ or ▼ on a table cell that differs significantly from the rest. The dark
 * tones stay readable on the darkest cell shading.
 */
export function SignificantMark({ sig }: { sig?: "higher" | "lower" | null }) {
  if (!sig) return null;
  const higher = sig === "higher";
  return (
    <span className={higher ? "text-emerald-900 dark:text-emerald-400" : "text-orange-900 dark:text-orange-400"}>
      {" "}
      <span aria-hidden>{higher ? "▲" : "▼"}</span>
      <span className="sr-only">significantly {sig}</span>
    </span>
  );
}
