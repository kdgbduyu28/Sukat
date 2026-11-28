import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useChartTheme } from "../chartTheme";
import type { Annotation, NpsTrendRow } from "../types";
import { noteLines } from "./noteLines";
import { describePoint, SignificanceNote, trendDot } from "./chartDots";

interface Props {
  rows: NpsTrendRow[];
  brands: string[];
  colors: Record<string, string>; // a brand keeps its colour while it's on the chart
  brandName: (slug: string) => string;
  height?: number;
  notes?: Annotation[]; // shown as numbered lines on their months
}

/** Pivot [{wave, brand, nps}] into one row per wave with a column per brand. */
export function pivotTrend(rows: NpsTrendRow[]) {
  const byWave = new Map<string, Record<string, string | number | boolean | null>>();
  for (const row of rows) {
    const entry = byWave.get(row.wave) ?? { wave: row.wave };
    entry[row.brand] = row.nps;
    entry[`${row.brand}__low`] = row.low_base;
    if (row.window_start && row.window_start !== row.wave) entry[`${row.brand}__from`] = row.window_start;
    if (row.significant !== undefined) {
      entry[`${row.brand}__sig`] = row.significant;
      entry[`${row.brand}__chg`] = row.change ?? null;
      entry[`${row.brand}__vs`] = row.vs_wave ?? null;
    }
    byWave.set(row.wave, entry);
  }
  return [...byWave.values()];
}

export function NpsTrendChart({ rows, brands, colors, brandName, height = 280, notes }: Props) {
  const theme = useChartTheme();
  return (
    <>
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={pivotTrend(rows)} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
          <CartesianGrid stroke={theme.grid} vertical={false} />
          <XAxis dataKey="wave" {...theme.axisProps} minTickGap={24} />
          <YAxis {...theme.axisProps} domain={["auto", "auto"]} width={44} />
          <Tooltip
            {...theme.tooltip}
            formatter={(value, name, item) => [
              describePoint(value, item.payload as Record<string, unknown>, String(name)),
              brandName(String(name)),
            ]}
          />
          {noteLines(notes, [...new Set(rows.map((r) => r.wave))], theme)}
          {brands.length > 1 && <Legend formatter={(value) => brandName(String(value))} wrapperStyle={{ fontSize: 12 }} />}
          {brands.map((brand) => (
            <Line
              key={brand}
              dataKey={brand}
              stroke={colors[brand]}
              strokeWidth={2}
              dot={trendDot(brand, colors[brand], theme)}
              activeDot={{ r: 4, strokeWidth: 2, stroke: theme.surface }}
              connectNulls
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <SignificanceNote show={rows.some((r) => r.significant)} lowBase={rows.some((r) => r.low_base)} />
    </>
  );
}
