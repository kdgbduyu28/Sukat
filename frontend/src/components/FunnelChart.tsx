import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { barText } from "../chartText";
import { useChartTheme } from "../chartTheme";
import type { FunnelRow } from "../types";
import { ChartFigure, legendText } from "./ChartFigure";

interface Props {
  rows: FunnelRow[];
  /** Called with the brand's slug when its bars are clicked (mouse only: the table view has links). */
  onBrand?: (slug: string) => void;
}

/** Awareness → consideration → preference per brand, best-considered first. */
export function FunnelChart({ rows, onBrand }: Props) {
  const theme = useChartTheme();
  const bySlug = (name?: string) => rows.find((r) => r.name === name)?.brand;
  const description = barText(
    "Bar chart, brand funnel, best considered first",
    rows.map((r) => ({ name: r.name, value: `${r.aware_pct}% aware, ${r.considered_pct}% would consider, ${r.preferred_pct}% prefer` })),
  );
  return (
    <ChartFigure label={description}>
      <ResponsiveContainer width="100%" height={Math.max(220, rows.length * 34)}>
        <BarChart
          data={rows}
          layout="vertical"
          barGap={2}
          margin={{ top: 0, right: 16, bottom: 0, left: 0 }}
          onClick={(state) => {
            const slug = bySlug(state?.activeLabel as string | undefined);
            if (slug && onBrand) onBrand(slug);
          }}
          style={{ cursor: onBrand ? "pointer" : undefined }}
        >
          <CartesianGrid stroke={theme.grid} horizontal={false} />
          <XAxis type="number" domain={[0, 100]} unit="%" {...theme.axisProps} />
          <YAxis type="category" dataKey="name" width={72} {...theme.axisProps} />
          <Tooltip {...theme.tooltip} formatter={(value) => `${value}%`} cursor={{ fill: theme.grid, opacity: 0.4 }} />
          <Legend formatter={legendText(theme.ink.primary)} wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="aware_pct" name="Aware" fill={theme.funnel.aware} radius={[0, 4, 4, 0]} isAnimationActive={false} />
          <Bar dataKey="considered_pct" name="Would consider" fill={theme.funnel.considered} radius={[0, 4, 4, 0]} isAnimationActive={false} />
          <Bar dataKey="preferred_pct" name="Prefer" fill={theme.funnel.preferred} radius={[0, 4, 4, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </ChartFigure>
  );
}
