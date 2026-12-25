import { useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { barText } from "../chartText";
import { useChartTheme } from "../chartTheme";
import { useApi, useDebounced } from "../hooks";
import type { SampleSize } from "../types";
import { ChartFigure } from "./ChartFigure";
import { Panel } from "./Panel";

/**
 * Plan a survey before fieldwork: how many people it takes to flag a change
 * of a given size, and the smallest change a sample of n can flag. Weighting
 * costs precision, so the interviews needed are scaled by the latest month's
 * weighting efficiency.
 */
export function SampleSizePanel() {
  const theme = useChartTheme();
  const [p, setP] = useState(30);
  const [change, setChange] = useState(5);
  const [n, setN] = useState(1000);
  const [confidence, setConfidence] = useState(95);
  const [power, setPower] = useState(80);
  const query = useDebounced(new URLSearchParams({ p: String(p), change: String(change), n: String(n), confidence: String(confidence), power: String(power) }).toString(), 300);
  const result = useApi<SampleSize>(`/api/tools/sample-size/?${query}`);
  const data = result.data;

  const number = (label: string, value: number, set: (v: number) => void, min: number, max: number, step: number, unit = "") => (
    <label className="flex flex-col gap-1 text-xs">
      <span className="muted">{label}</span>
      <span className="flex items-center gap-1">
        <input
          type="number"
          className="select w-24 tabular-nums"
          value={value}
          min={min}
          max={max}
          step={step}
          onChange={(e) => {
            const next = Number(e.target.value);
            if (Number.isFinite(next)) set(Math.min(max, Math.max(min, next)));
          }}
        />
        {unit && <span className="muted">{unit}</span>}
      </span>
    </label>
  );

  return (
    <Panel
      title="Sample size calculator"
      subtitle="How many people a survey needs to flag a change, and the smallest change a sample can flag. Two equal groups, such as this month against last."
      loading={result.isFetching}
      error={result.error}
      table={data && { columns: ["People per group", "Smallest change flagged (pts)"], rows: data.curve.map((c) => [c.n, c.detectable]) }}
    >
      <div className="flex flex-wrap items-end gap-4">
        {number("Expected level", p, setP, 1, 99, 1, "%")}
        {number("Change to detect", change, setChange, 0.5, 50, 0.5, "pts")}
        {number("People per group", n, setN, 10, 1_000_000, 50)}
        <label className="flex flex-col gap-1 text-xs">
          <span className="muted">Confidence</span>
          <select className="select" value={confidence} onChange={(e) => setConfidence(Number(e.target.value))}>
            {[90, 95, 99].map((c) => <option key={c} value={c}>{c}%</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs">
          <span className="muted">Power</span>
          <select className="select" value={power} onChange={(e) => setPower(Number(e.target.value))}>
            {[80, 90].map((c) => <option key={c} value={c}>{c}%</option>)}
          </select>
        </label>
      </div>

      {data && (
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <div className="space-y-3 text-sm" aria-live="polite">
            <p>
              To flag a <b>{change}-point</b> change around {p}%, you need{" "}
              <b className="tabular-nums">{data.needed?.toLocaleString() ?? "–"}</b> people per group, or{" "}
              <b className="tabular-nums">{data.needed_weighted?.toLocaleString() ?? "–"}</b> interviews once weighting is
              allowed for (it ran at {data.efficiency}% efficiency last month).
            </p>
            <p>
              With <b className="tabular-nums">{n.toLocaleString()}</b> per group, the smallest change you'd reliably flag is{" "}
              <b className="tabular-nums">{data.detectable ?? "–"} points</b>.
            </p>
            <p className="muted text-xs">
              "Reliably" means {power}% of the time ({power}% power) at {confidence}% confidence. Changes smaller than this
              can still be real; the survey just can't tell them from noise.
            </p>
          </div>
          <div>
            <ChartFigure
              label={barText(
                "Line chart, smallest change flagged by people per group",
                data.curve.map((c) => ({ name: c.n.toLocaleString(), value: c.detectable === null ? "none" : `${c.detectable} points` })),
              )}
            >
              <ResponsiveContainer width="100%" height={200}>
                <LineChart data={data.curve} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
                  <CartesianGrid stroke={theme.grid} vertical={false} />
                  <XAxis dataKey="n" {...theme.axisProps} tickFormatter={(v) => (v >= 1000 ? `${v / 1000}k` : String(v))} />
                  <YAxis {...theme.axisProps} unit=" pts" width={56} />
                  <Tooltip {...theme.tooltip} labelFormatter={(v) => `${Number(v).toLocaleString()} per group`} formatter={(v) => [`${v} pts`, "Smallest change"]} />
                  <ReferenceLine y={change} stroke={theme.ink.muted} strokeDasharray="3 3" />
                  <Line dataKey="detectable" stroke={theme.series[0]} strokeWidth={2} dot={{ r: 2 }} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </ChartFigure>
            <p className="muted text-xs">Smallest change flagged, by people per group. Dashed: the change you want to detect.</p>
          </div>
        </div>
      )}
    </Panel>
  );
}
