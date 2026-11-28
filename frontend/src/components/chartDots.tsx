import type { ChartTheme } from "../chartTheme";
import { useConfidence } from "../hooks";

interface DotProps {
  cx?: number;
  cy?: number;
  payload?: Record<string, unknown>;
}

/**
 * The dot drawn on each point of a trend line:
 * - a coloured ring with an arrow when the move from the previous month is
 *   statistically significant (green up, orange down),
 * - a hollow dot when the point rests on fewer than 50 people,
 * - nothing otherwise, so the line stays clean.
 * Reads `<key>__sig`, `<key>__chg` and `<key>__low` from the pivoted row.
 */
export function trendDot(key: string, color: string, theme: ChartTheme) {
  return function TrendDot({ cx, cy, payload }: DotProps) {
    const id = `${key}-${cx}`;
    if (cx === undefined || cy === undefined || !payload) return <g key={id} />;
    if (payload[`${key}__sig`]) {
      const up = Number(payload[`${key}__chg`]) > 0;
      const tone = up ? theme.up : theme.down;
      return (
        <g key={id}>
          <circle cx={cx} cy={cy} r={6} fill={theme.surface} stroke={tone} strokeWidth={2.5} />
          <path
            d={up ? `M${cx - 3},${cy + 1.5} L${cx},${cy - 2.5} L${cx + 3},${cy + 1.5}Z` : `M${cx - 3},${cy - 1.5} L${cx},${cy + 2.5} L${cx + 3},${cy - 1.5}Z`}
            fill={tone}
          />
        </g>
      );
    }
    if (payload[`${key}__low`]) {
      return <circle key={id} cx={cx} cy={cy} r={4} fill={theme.surface} stroke={color} strokeWidth={2} />;
    }
    return <g key={id} />;
  };
}

/** Tooltip text for a point: value plus "▲ +4.1 vs 2025-11 (significant)" when it moved for real. */
export function describePoint(value: unknown, payload: Record<string, unknown>, key: string, unit = ""): string {
  let text = `${value}${unit}`;
  if (payload[`${key}__moe`] != null) text += ` ±${payload[`${key}__moe`]}`;
  if (payload[`${key}__from`]) text += ` (${payload[`${key}__from`]} to ${payload.wave})`;
  if (payload[`${key}__low`]) text += " (low base)";
  if (payload[`${key}__sig`]) {
    const change = Number(payload[`${key}__chg`]);
    text += ` · ${change > 0 ? "▲ +" : "▼ "}${change}${unit} vs ${payload[`${key}__vs`]}, significant`;
  }
  return text;
}

export function SignificanceNote({ show, lowBase, band = false }: { show: boolean; lowBase: boolean; band?: boolean }) {
  const confidence = useConfidence();
  if (!show && !lowBase && !band) return null;
  return (
    <p className="muted mt-1 text-xs">
      {show && `Ringed arrows: a change from the previous point that's statistically significant (${confidence}%). `}
      {lowBase && "Hollow dots: fewer than 50 respondents, so indicative only. "}
      {band && `Shading: the ${confidence}% margin of error.`}
    </p>
  );
}
