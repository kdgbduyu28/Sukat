import { useApi, useConfidence } from "../hooks";
import { linkProps } from "../router";
import type { Movers } from "../types";
import { SignificantBadge } from "./LowBaseBadge";
import { Panel } from "./Panel";

/** "This month's movers": brands whose consideration or NPS changed for real since last month. */
export function MoversPanel({ query }: { query: string }) {
  const result = useApi<Movers>(`/api/movers/${query ? `?${query}` : ""}`);
  const data = result.data;
  const confidence = useConfidence();
  const real = (data?.data ?? []).filter((r) => r.consider_significant || r.nps_significant);

  return (
    <Panel
      title={data?.latest ? `Movers: ${data.latest} against ${data.previous}` : "Movers"}
      subtitle={`Brands whose consideration or NPS changed significantly (${confidence}%) since the month before`}
      meta={data?.meta}
      loading={result.isFetching}
      error={result.error}
      table={
        data && {
          columns: ["Brand", "Consider now %", "Consider change (pts)", "Consider significant", "NPS now", "NPS change", "NPS significant"],
          rows: data.data.map((r) => [
            r.name, r.a.considered_pct, r.consider_diff, r.consider_significant ? "yes" : "",
            r.a.nps, r.nps_diff, r.nps_significant ? "yes" : "",
          ]),
        }
      }
    >
      {data && real.length === 0 && (
        <p className="muted text-sm">No significant changes this month under these filters. That's normal: most months, most brands hold steady.</p>
      )}
      {real.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {real.map((r) => (
            <li key={r.brand}>
              <a
                {...linkProps(`/brands/${r.brand}${query ? `?${query}` : ""}`)}
                className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-1.5 text-sm hover:border-indigo-400 dark:border-zinc-800 dark:hover:border-indigo-500"
              >
                <span className="font-medium">{r.name}</span>
                {r.consider_significant && (
                  <span className="flex items-center gap-1">
                    <span className="muted text-xs">consider</span>
                    <SignificantBadge value={r.consider_diff} unit=" pts" />
                  </span>
                )}
                {r.nps_significant && r.nps_diff !== null && (
                  <span className="flex items-center gap-1">
                    <span className="muted text-xs">NPS</span>
                    <SignificantBadge value={r.nps_diff} />
                  </span>
                )}
              </a>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
