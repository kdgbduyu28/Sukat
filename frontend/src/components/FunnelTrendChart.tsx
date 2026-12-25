import { Area, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { trendText } from "../chartText";
import { DASHES, useChartTheme } from "../chartTheme";
import type { Annotation, FunnelTrendRow } from "../types";
import { ChartFigure, legendText } from "./ChartFigure";
import { noteLines } from "./noteLines";
import { describePoint, SignificanceNote, trendDot } from "./chartDots";

const STAGES = [
  { key: "aware_pct", name: "Aware", tone: "aware" },
  { key: "considered_pct", name: "Would consider", tone: "considered" },
  { key: "preferred_pct", name: "Prefer", tone: "preferred" },
] as const;

/** One brand's funnel month by month; real moves in consideration are marked. */
export function FunnelTrendChart({ rows, notes }: { rows: FunnelTrendRow[]; notes?: Annotation[] }) {
  const theme = useChartTheme();
  const data = rows.map((row) => ({
    ...row,
    considered_pct__sig: row.significant,
    considered_pct__chg: row.change,
    considered_pct__vs: row.vs_wave,
    aware_pct__low: row.low_base,
    considered_pct__low: row.low_base,
    considered_pct__moe: row.considered_moe ?? undefined,
    considered_band:
      row.considered_moe != null ? [row.considered_pct - row.considered_moe, row.considered_pct + row.considered_moe] : undefined,
    preferred_pct__low: row.low_base,
    ...(row.window_start && row.window_start !== row.wave
      ? { aware_pct__from: row.window_start, considered_pct__from: row.window_start, preferred_pct__from: row.window_start }
      : {}),
  }));
  const description = trendText(
    "Line chart, funnel by month",
    STAGES.map((stage) => ({ name: stage.name, points: rows.map((r) => ({ wave: r.wave, value: r[stage.key] })), unit: "%" })),
  );
  return (
    <>
      <ChartFigure label={description}>
        <ResponsiveContainer width="100%" height={280}>
          <ComposedChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
            <CartesianGrid stroke={theme.grid} vertical={false} />
            <XAxis dataKey="wave" {...theme.axisProps} minTickGap={24} />
            <YAxis {...theme.axisProps} domain={[0, 100]} unit="%" width={48} />
            <Tooltip
              {...theme.tooltip}
              formatter={(value, name, item) => {
                const stage = STAGES.find((s) => s.name === name)!;
                return [describePoint(value, item.payload as Record<string, unknown>, stage.key, "%"), name];
              }}
            />
            {noteLines(notes, rows.map((r) => r.wave), theme)}
            <Legend formatter={legendText(theme.ink.primary)} wrapperStyle={{ fontSize: 12 }} />
            <Area
              dataKey="considered_band"
              stroke="none"
              fill={theme.funnel.considered}
              fillOpacity={0.12}
              isAnimationActive={false}
              legendType="none"
              tooltipType="none"
              activeDot={false}
            />
            {STAGES.map((stage, i) => (
              <Line
                key={stage.key}
                dataKey={stage.key}
                name={stage.name}
                stroke={theme.funnel[stage.tone]}
                strokeWidth={2}
                strokeDasharray={DASHES[i]}
                legendType="plainline"
                dot={trendDot(stage.key, theme.funnel[stage.tone], theme)}
                activeDot={{ r: 4, strokeWidth: 2, stroke: theme.surface }}
                isAnimationActive={false}
              />
            ))}
          </ComposedChart>
        </ResponsiveContainer>
      </ChartFigure>
      <SignificanceNote show={rows.some((r) => r.significant)} lowBase={rows.some((r) => r.low_base)} band={rows.some((r) => r.considered_moe != null)} />
    </>
  );
}
