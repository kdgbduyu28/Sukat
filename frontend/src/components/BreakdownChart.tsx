import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { barText } from "../chartText";
import { useChartTheme } from "../chartTheme";
import type { BreakdownRow } from "../types";
import { ChartFigure } from "./ChartFigure";

interface Props {
  rows: BreakdownRow[];
  label: (segment: string) => string;
  unit: string;
  what: string; // what the bars measure, for the chart's description
}

/** One metric across segments. Segments with too few people are greyed out. */
export function BreakdownChart({ rows, label, unit, what }: Props) {
  const theme = useChartTheme();
  const data = rows.map((row) => ({ ...row, name: `${label(row.segment)}${row.low_base ? " *" : ""}` }));
  const anyLowBase = rows.some((row) => row.low_base);
  const tilt = rows.length > 6;
  const description = barText(
    `Bar chart, ${what}`,
    rows.map((row) => ({
      name: label(row.segment),
      value: `${row.value === null ? "no data" : `${row.value}${unit}`}${row.low_base ? " (low base)" : ""}`,
    })),
  );
  return (
    <>
      <ChartFigure label={description}>
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
            <CartesianGrid stroke={theme.grid} vertical={false} />
            <XAxis dataKey="name" {...theme.axisProps} interval={0} angle={tilt ? -30 : 0} textAnchor={tilt ? "end" : "middle"} height={tilt ? 64 : 30} />
            <YAxis {...theme.axisProps} width={44} unit={unit} />
            <ReferenceLine y={0} stroke={theme.axis} />
            <Tooltip
              {...theme.tooltip}
              cursor={{ fill: theme.grid, opacity: 0.4 }}
              formatter={(value, _name, item) => {
                const row = item.payload as BreakdownRow;
                return [`${value ?? "–"}${unit} (n=${row.n}${row.low_base ? ", low base" : ""})`, "Value"];
              }}
            />
            <Bar dataKey="value" radius={[4, 4, 0, 0]} isAnimationActive={false}>
              {data.map((row) => (
                <Cell key={row.segment} fill={row.low_base ? theme.lowBase : theme.series[0]} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </ChartFigure>
      {anyLowBase && <p className="muted mt-1 text-xs">Grey bars marked *: fewer than 50 respondents, so treat them as indicative only.</p>}
    </>
  );
}
