import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { barText } from "../chartText";
import { useChartTheme } from "../chartTheme";
import type { CompareRow } from "../types";
import { ChartFigure, legendText } from "./ChartFigure";

/** Consideration in group A against group B for each brand. */
export function CompareChart({ rows }: { rows: CompareRow[] }) {
  const theme = useChartTheme();
  const data = rows.map((row) => ({
    name: row.name,
    a: row.a.considered_pct,
    b: row.b.considered_pct,
    sig: row.consider_significant,
    diff: row.consider_diff,
  }));
  const description = barText(
    "Bar chart, consideration in group A against group B",
    data.map((d) => ({ name: d.name, value: `${d.a}% against ${d.b}%${d.sig ? ", significant" : ""}` })),
  );
  return (
    <ChartFigure label={description}>
      <ResponsiveContainer width="100%" height={Math.max(240, rows.length * 32)}>
        <BarChart data={data} layout="vertical" barGap={1} margin={{ top: 0, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={theme.grid} horizontal={false} />
          <XAxis type="number" unit="%" {...theme.axisProps} />
          <YAxis
            type="category"
            dataKey="name"
            width={84}
            {...theme.axisProps}
            tickFormatter={(name: string) => (data.find((d) => d.name === name)?.sig ? `${name} ●` : name)}
          />
          <Tooltip
            {...theme.tooltip}
            cursor={{ fill: theme.grid, opacity: 0.4 }}
            formatter={(value, name) => [`${value}%`, name === "a" ? "Group A" : "Group B"]}
          />
          <Legend wrapperStyle={{ fontSize: 12 }} formatter={legendText(theme.ink.primary, (value) => (value === "a" ? "Group A" : "Group B"))} />
          <Bar dataKey="a" fill={theme.series[0]} radius={[0, 4, 4, 0]} isAnimationActive={false} />
          <Bar dataKey="b" fill={theme.series[1]} radius={[0, 4, 4, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </ChartFigure>
  );
}
