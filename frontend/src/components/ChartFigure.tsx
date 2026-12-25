import type { ReactNode } from "react";

/**
 * A chart as one image with a description. Without it a screen reader reads
 * the axis labels as loose numbers.
 */
export function ChartFigure({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="img" aria-label={label}>
      {children}
    </div>
  );
}

/**
 * Legend text in the normal text colour, next to the coloured icon. Recharts
 * writes it in the series colour, which is too faint to read for some.
 */
export function legendText(color: string, name: (value: string) => string = (value) => value) {
  return function LegendText(value: unknown) {
    return <span style={{ color }}>{name(String(value))}</span>;
  };
}
