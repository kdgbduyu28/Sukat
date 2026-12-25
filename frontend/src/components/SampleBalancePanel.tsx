import { useState } from "react";
import { useApi } from "../hooks";
import type { Meta, SampleBalance } from "../types";
import { Panel } from "./Panel";

const DIMENSIONS = [
  { value: "age_band", label: "Age" },
  { value: "gender", label: "Gender" },
  { value: "region", label: "Region" },
] as const;

/**
 * One month's sample against the UK: the raw share, the share after
 * weighting, and the target. Shows why weighting is needed (the young are
 * over-represented) and that it worked.
 */
export function SampleBalancePanel({ meta }: { meta: Meta }) {
  const [wave, setWave] = useState(meta.waves.at(-1) ?? "");
  const [dimension, setDimension] = useState<(typeof DIMENSIONS)[number]["value"]>("age_band");
  const result = useApi<SampleBalance>(`/api/waves/sample/${wave ? `?wave=${wave}` : ""}`);
  const rows = (result.data?.rows ?? []).filter((r) => r.dimension === dimension);
  const max = Math.max(1, ...rows.flatMap((r) => [r.sample_pct, r.weighted_pct, r.target_pct]));

  return (
    <Panel
      title="Sample against the UK"
      subtitle={`${result.data?.n.toLocaleString() ?? "…"} respondents in ${wave}: as interviewed, after weighting, and the UK target`}
      loading={result.isFetching}
      error={result.error}
      controls={
        <>
          <div className="flex gap-1">
            {DIMENSIONS.map((d) => (
              <button
                key={d.value}
                type="button"
                aria-pressed={d.value === dimension}
                onClick={() => setDimension(d.value)}
                className={`chip ${d.value === dimension ? "chip-on" : "chip-off"}`}
              >
                {d.label}
              </button>
            ))}
          </div>
          <select className="select" aria-label="Survey month" value={wave} onChange={(e) => setWave(e.target.value)}>
            {[...meta.waves].reverse().map((w) => <option key={w}>{w}</option>)}
          </select>
        </>
      }
      table={{
        columns: ["Group", "Sample %", "Weighted %", "UK target %", "Respondents"],
        rows: rows.map((r) => [r.label, r.sample_pct, r.weighted_pct, r.target_pct, r.n]),
      }}
    >
      <div className="space-y-2">
        {rows.map((r) => (
          <div key={r.value} className="grid grid-cols-[8rem_1fr] items-center gap-3 text-sm">
            <span className="truncate">{r.label}</span>
            <div className="space-y-0.5" title={`Sample ${r.sample_pct}% · weighted ${r.weighted_pct}% · UK ${r.target_pct}%`}>
              <Bar name="As interviewed" pct={r.sample_pct} max={max} tone="bg-slate-400 dark:bg-zinc-500" />
              <Bar name="Weighted" pct={r.weighted_pct} max={max} tone="bg-indigo-600 dark:bg-indigo-400" />
              <Bar name="UK target" pct={r.target_pct} max={max} tone="bg-orange-500 dark:bg-orange-400" />
            </div>
          </div>
        ))}
      </div>
      <p className="muted mt-3 flex flex-wrap gap-4 text-xs">
        <span><span className="mr-1 inline-block h-2 w-3 rounded-sm bg-slate-400 dark:bg-zinc-500" />As interviewed</span>
        <span><span className="mr-1 inline-block h-2 w-3 rounded-sm bg-indigo-600 dark:bg-indigo-400" />Weighted</span>
        <span><span className="mr-1 inline-block h-2 w-3 rounded-sm bg-orange-500 dark:bg-orange-400" />UK target</span>
      </p>
    </Panel>
  );
}

function Bar({ name, pct, max, tone }: { name: string; pct: number; max: number; tone: string }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 flex-1 overflow-hidden rounded bg-slate-100 dark:bg-zinc-800">
        <div className={`h-full rounded ${tone}`} style={{ width: `${(100 * pct) / max}%` }} />
      </div>
      <span className="muted w-10 text-right text-xs tabular-nums"><span className="sr-only">{name} </span>{pct}%</span>
    </div>
  );
}
