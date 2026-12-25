import type { ReactNode } from "react";
import { useApi } from "../hooks";
import type { SystemStatus } from "../types";
import { Panel } from "./Panel";
import { ScrollArea } from "./ScrollArea";

/** Bytes as "1.4 GB", "229 MB". */
export function formatBytes(bytes: number): string {
  const units = ["B", "kB", "MB", "GB", "TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value >= 10 || unit === 0 ? Math.round(value) : value.toFixed(1)} ${units[unit]}`;
}

/**
 * The backend at a glance: how much data, how big each table is (raw
 * against summary, which is the point of the summaries), when they were
 * last rebuilt, recent imports, and how often answers come from the cache.
 */
export function SystemPage() {
  const result = useApi<SystemStatus>("/api/system/");
  const data = result.data;
  const biggest = Math.max(1, ...(data?.tables ?? []).map((t) => t.size_bytes));

  return (
    <div className="grid gap-4">
      <div className="flex items-center gap-3">
        <h1 className="mr-auto text-2xl font-semibold">System</h1>
        <button type="button" className="chip chip-off" onClick={() => result.refetch()} disabled={result.isFetching}>
          {result.isFetching ? "Refreshing…" : "Refresh"}
        </button>
      </div>

      {result.error ? (
        <Panel title="System" error={result.error}>
          {null}
        </Panel>
      ) : (
        <>
          <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Tile term="Respondents" value={data?.data.respondents.toLocaleString()} note={data && `${data.data.waves} months, latest ${data.data.latest_wave}`} />
            <Tile term="Database" value={data && formatBytes(data.database.size_bytes)} note={data && `${data.database.engine} ${data.database.postgres}`} />
            <Tile
              term="Cache hit rate"
              value={data?.cache.hit_rate_pct == null ? "–" : `${data.cache.hit_rate_pct}%`}
              note={data && `${data.cache.hits} hits · ${data.cache.misses} computed · ${data.cache.not_modified} not modified (304)`}
            />
            <Tile
              term="Summaries"
              value={data && `v${data.summaries.version}`}
              note={data?.summaries.built_at ? `rebuilt ${new Date(data.summaries.built_at).toLocaleString()}` : "never built"}
            />
          </dl>

          <Panel
            title="Tables"
            subtitle="Rows and size on disk (with indexes). The summaries answer most questions from a fraction of the raw data's size."
            loading={result.isFetching}
            table={data && { columns: ["Table", "Rows", "Bytes"], rows: data.tables.map((t) => [t.label, t.rows, t.size_bytes]) }}
          >
            <div className="space-y-2">
              {(data?.tables ?? []).map((t) => (
                <div key={t.table} className="grid grid-cols-[minmax(0,1fr)_5.5rem_4rem] items-center gap-3 sm:grid-cols-[11rem_1fr_6rem_5rem] text-sm tabular-nums">
                  <span className="truncate" title={t.table}>{t.label}</span>
                  <span className="hidden h-2 overflow-hidden rounded bg-slate-100 dark:bg-zinc-800 sm:block" aria-hidden>
                    <span
                      className={`block h-full rounded ${t.table.includes("summary") ? "bg-emerald-500" : "bg-indigo-600 dark:bg-indigo-400"}`}
                      style={{ width: `${(100 * t.size_bytes) / biggest}%` }}
                    />
                  </span>
                  <span className="text-right">{t.rows.toLocaleString()}</span>
                  <span className="muted text-right">{formatBytes(t.size_bytes)}</span>
                </div>
              ))}
            </div>
            <p className="muted mt-3 text-xs">
              Row counts are Postgres' own estimates, refreshed by ANALYZE after every load: within a fraction of a
              percent, without counting ten million rows. Cache counts are for this server process since it started.
            </p>
          </Panel>

          <Panel title="Recent imports" subtitle="Monthly CSV uploads from the Django admin, newest first">
            {data && data.imports.length === 0 ? (
              <p className="muted text-sm">No imports yet: the data came from the seed.</p>
            ) : (
              <ScrollArea label="Recent imports table" className="overflow-x-auto">
                <table className="w-full text-sm tabular-nums">
                  <thead className="muted text-left text-xs">
                    <tr>
                      <th scope="col" className="py-1 font-medium">Month</th>
                      <th scope="col" className="py-1 font-medium">Result</th>
                      <th scope="col" className="py-1 text-right font-medium">Rows</th>
                      <th scope="col" className="py-1 text-right font-medium">Seconds</th>
                      <th scope="col" className="py-1 text-right font-medium">When</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(data?.imports ?? []).map((job) => (
                      <tr key={job.created_at} className="border-t border-slate-200 dark:border-zinc-800">
                        <td className="py-1">{job.month}</td>
                        <td className={`py-1 ${job.status === "done" ? "text-emerald-700 dark:text-emerald-400" : "text-orange-700 dark:text-orange-400"}`}>
                          {job.status === "done" ? "Loaded" : "Rejected"}
                        </td>
                        <td className="py-1 text-right">{job.rows.toLocaleString()}</td>
                        <td className="py-1 text-right">{job.seconds}</td>
                        <td className="muted py-1 text-right">{new Date(job.created_at).toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </ScrollArea>
            )}
          </Panel>
        </>
      )}
    </div>
  );
}

function Tile({ term, value, note }: { term: string; value?: ReactNode; note?: ReactNode }) {
  return (
    <div className="card">
      <dt className="muted text-xs">{term}</dt>
      <dd className="mt-1 text-2xl font-semibold tabular-nums">{value ?? "…"}</dd>
      {note && <dd className="muted mt-1 text-xs">{note}</dd>}
    </div>
  );
}
