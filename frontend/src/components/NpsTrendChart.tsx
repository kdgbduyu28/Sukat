import { Area, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { trendText } from "../chartText";
import { dashOf, useChartTheme } from "../chartTheme";
import type { Annotation, NpsTrendRow } from "../types";
import { ChartFigure, legendText } from "./ChartFigure";
import { noteLines } from "./noteLines";
import { describePoint, SignificanceNote, trendDot } from "./chartDots";

interface Props {
  rows: NpsTrendRow[];
  brands: string[];
  colors: Record<string, string>; // a brand keeps its colour while it's on the chart
  brandName: (slug: string) => string;
  height?: number;
  notes?: Annotation[]; // shown as numbered lines on their months
  band?: boolean; // shade each line's 95% margin of error
  what?: string; // what the lines measure, for the chart's description
  unit?: string;
}

/** Pivot [{wave, brand, nps}] into one row per wave with a column per brand. */
export function pivotTrend(rows: NpsTrendRow[]) {
  const byWave = new Map<string, Record<string, string | number | boolean | null>>();
  for (const row of rows) {
    const entry = byWave.get(row.wave) ?? { wave: row.wave };
    entry[row.brand] = row.nps;
    entry[`${row.brand}__low`] = row.low_base;
    if (row.nps !== null && row.moe != null) {
      entry[`${row.brand}__moe`] = row.moe;
      entry[`${row.brand}__band`] = [row.nps - row.moe, row.nps + row.moe] as unknown as number;
    }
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

export function NpsTrendChart({ rows, brands, colors, brandName, height = 280, notes, band = false, what = "NPS by month", unit = "" }: Props) {
  const theme = useChartTheme();
  const description = trendText(
    `Line chart, ${what}`,
    brands.map((brand) => ({
      name: brandName(brand),
      points: rows.filter((r) => r.brand === brand).map((r) => ({ wave: r.wave, value: r.nps })),
      unit,
    })),
  );
  return (
    <>
      <ChartFigure label={description}>
        <ResponsiveContainer width="100%" height={height}>
          <ComposedChart data={pivotTrend(rows)} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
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
            {brands.length > 1 && <Legend formatter={legendText(theme.ink.primary, brandName)} wrapperStyle={{ fontSize: 12 }} />}
            {band &&
              brands.map((brand) => (
                <Area
                  key={`${brand}-band`}
                  dataKey={`${brand}__band`}
                  stroke="none"
                  fill={colors[brand]}
                  fillOpacity={0.12}
                  connectNulls
                  isAnimationActive={false}
                  legendType="none"
                  tooltipType="none"
                  activeDot={false}
                />
              ))}
            {brands.map((brand) => (
              <Line
                key={brand}
                dataKey={brand}
                stroke={colors[brand]}
                strokeWidth={2}
                strokeDasharray={dashOf(theme, colors[brand])}
                legendType="plainline"
                dot={trendDot(brand, colors[brand], theme)}
                activeDot={{ r: 4, strokeWidth: 2, stroke: theme.surface }}
                connectNulls
                isAnimationActive={false}
              />
            ))}
          </ComposedChart>
        </ResponsiveContainer>
      </ChartFigure>
      <SignificanceNote show={rows.some((r) => r.significant)} lowBase={rows.some((r) => r.low_base)} band={band} />
    </>
  );
}
