import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { barText } from "../chartText";
import { useChartTheme } from "../chartTheme";
import type { ProfileRow } from "../types";
import { ChartFigure, legendText } from "./ChartFigure";

interface Props {
  rows: ProfileRow[]; // one dimension's rows
  label: (segment: string) => string;
  brandName: string;
}

/** Each segment's share of the brand's drivers next to its share of everyone. */
export function ProfileChart({ rows, label, brandName }: Props) {
  const theme = useChartTheme();
  const data = rows.map((row) => ({ ...row, name: label(row.segment) }));
  const description = barText(
    `Bar chart, ${brandName} drivers against everyone`,
    data.map((d) => ({ name: d.name, value: `${d.drivers_pct}% against ${d.market_pct}%` })),
  );
  return (
    <ChartFigure label={description}>
      <ResponsiveContainer width="100%" height={Math.max(200, rows.length * 38)}>
        <BarChart data={data} layout="vertical" barGap={2} margin={{ top: 0, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={theme.grid} horizontal={false} />
          <XAxis type="number" unit="%" {...theme.axisProps} />
          <YAxis type="category" dataKey="name" width={110} {...theme.axisProps} />
          <Tooltip
            {...theme.tooltip}
            cursor={{ fill: theme.grid, opacity: 0.4 }}
            formatter={(value, name, item) =>
              name === "drivers_pct"
                ? [`${value}% (n=${(item.payload as ProfileRow).n})`, `${brandName} drivers`]
                : [`${value}%`, "Everyone"]
            }
          />
          <Legend
            wrapperStyle={{ fontSize: 12 }}
            formatter={legendText(theme.ink.primary, (value) => (value === "drivers_pct" ? `${brandName} drivers` : "Everyone"))}
          />
          <Bar dataKey="drivers_pct" fill={theme.series[0]} radius={[0, 4, 4, 0]} isAnimationActive={false} />
          <Bar dataKey="market_pct" fill={theme.lowBase} radius={[0, 4, 4, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </ChartFigure>
  );
}
