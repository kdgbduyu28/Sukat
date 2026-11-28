import { Area, AreaChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useChartTheme } from "../chartTheme";
import type { ShareRow } from "../types";

const OTHER = "__other";

/**
 * Shares over time. Stacked areas that fill 100% suit a few groups (fuel
 * types); with many small ones (20 brands) "Other" would swamp the chart,
 * so `lines` draws only the `top` largest, each on its own line.
 * Either way at most five hues, because more can't be told apart.
 */
export function ShareChart({
  rows,
  label,
  top = 5,
  lines = false,
}: {
  rows: ShareRow[];
  label: (value: string) => string;
  top?: number;
  lines?: boolean;
}) {
  const theme = useChartTheme();
  const latestWave = rows.at(-1)?.wave;
  const ranked = rows
    .filter((r) => r.wave === latestWave)
    .sort((a, b) => b.share_pct - a.share_pct)
    .map((r) => r.value);
  const keep = lines ? ranked.slice(0, top) : ranked.length > top ? ranked.slice(0, top - 1) : ranked;
  const hasOther = !lines && ranked.length > keep.length;

  const byWave = new Map<string, Record<string, number | string>>();
  for (const row of rows) {
    const entry = byWave.get(row.wave) ?? { wave: row.wave };
    const key = keep.includes(row.value) ? row.value : OTHER;
    if (lines && key === OTHER) continue;
    entry[key] = Math.round(((Number(entry[key]) || 0) + row.share_pct) * 10) / 10;
    byWave.set(row.wave, entry);
  }
  const series = [...keep, ...(hasOther ? [OTHER] : [])];
  const name = (key: string) => (key === OTHER ? "Other" : label(key));

  if (lines) {
    return (
      <ResponsiveContainer width="100%" height={300}>
        <LineChart data={[...byWave.values()]} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
          <CartesianGrid stroke={theme.grid} vertical={false} />
          <XAxis dataKey="wave" {...theme.axisProps} minTickGap={24} />
          <YAxis {...theme.axisProps} domain={[0, "auto"]} unit="%" width={48} />
          <Tooltip {...theme.tooltip} formatter={(value, key) => [`${value}%`, name(String(key))]} itemSorter={(item) => -Number(item.value)} />
          <Legend formatter={(value) => name(String(value))} wrapperStyle={{ fontSize: 12 }} />
          {series.map((key, i) => (
            <Line key={key} dataKey={key} stroke={theme.series[i]} strokeWidth={2} dot={false} isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={300}>
      <AreaChart data={[...byWave.values()]} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
        <CartesianGrid stroke={theme.grid} vertical={false} />
        <XAxis dataKey="wave" {...theme.axisProps} minTickGap={24} />
        <YAxis {...theme.axisProps} domain={[0, 100]} unit="%" width={48} allowDataOverflow />
        <Tooltip {...theme.tooltip} formatter={(value, key) => [`${value}%`, name(String(key))]} itemSorter={(item) => -Number(item.value)} />
        <Legend formatter={(value) => name(String(value))} wrapperStyle={{ fontSize: 12 }} />
        {series.map((key, i) => (
          <Area
            key={key}
            dataKey={key}
            stackId="share"
            stroke={key === OTHER ? theme.lowBase : theme.series[i]}
            fill={key === OTHER ? theme.lowBase : theme.series[i]}
            fillOpacity={0.75}
            isAnimationActive={false}
          />
        ))}
      </AreaChart>
    </ResponsiveContainer>
  );
}
