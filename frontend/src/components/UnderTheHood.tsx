import type { EnvelopeMeta } from "../types";

interface Props {
  metas: [string, EnvelopeMeta | undefined][];
  forceRaw?: boolean;
  onForceRaw?: (value: boolean) => void;
}

/** Shows which tables answered each panel and how long the database took. */
export function UnderTheHood({ metas, forceRaw, onForceRaw }: Props) {
  return (
    <section className="flex flex-wrap items-center gap-x-6 print:hidden gap-y-2 rounded-xl border border-dashed border-slate-300 bg-white/60 px-4 py-2 text-xs text-slate-600 dark:border-zinc-700 dark:bg-zinc-900/60 dark:text-zinc-400">
      <span className="font-semibold uppercase tracking-wide" title="Summary tables are pre-aggregated; raw tables hold every response">
        Under the hood
      </span>
      {metas.map(([name, meta]) => (
        <span key={name} className="tabular-nums">
          {name}:{" "}
          {meta ? (
            <>
              <span className={meta.source === "summary" ? "text-emerald-700 dark:text-emerald-400" : "text-orange-700 dark:text-orange-400"}>
                {meta.source}
              </span>{" "}
              · {meta.cached ? <span title={`From the cache; the database took ${meta.query_ms} ms the first time`}>cached</span> : `${meta.query_ms.toLocaleString()} ms`}
              {" "}· n={meta.n.toLocaleString()}
              {meta.weighted && <span className="text-indigo-600 dark:text-indigo-400"> · weighted</span>}
            </>
          ) : (
            "…"
          )}
        </span>
      ))}
      {onForceRaw && (
        <label className="ml-auto flex items-center gap-2">
          <input type="checkbox" checked={forceRaw} onChange={(e) => onForceRaw(e.target.checked)} />
          Force raw tables
        </label>
      )}
    </section>
  );
}
