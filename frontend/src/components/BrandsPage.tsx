import { buildQuery } from "../filters";
import { useApi, useDebounced, useUrlFilters } from "../hooks";
import { linkProps } from "../router";
import type { BrandNpsRow, Envelope, FunnelRow, Meta } from "../types";
import { FilterBar } from "./FilterBar";
import { LowBaseBadge } from "./LowBaseBadge";
import { Panel } from "./Panel";

/** Every brand at a glance, ranked by consideration, each linking to its page. */
export function BrandsPage({ meta }: { meta: Meta }) {
  const [filters, setFilters] = useUrlFilters(meta);
  const query = buildQuery(useDebounced(filters));
  const funnel = useApi<Envelope<FunnelRow>>(`/api/metrics/funnel/?${query}`);
  const nps = useApi<Envelope<BrandNpsRow>>(`/api/metrics/brand-nps/?${query}`);
  const npsBy = new Map(nps.data?.data.map((row) => [row.brand, row]));
  const rows = (funnel.data?.data ?? []).map((row, i) => ({ ...row, rank: i + 1, owners: npsBy.get(row.brand) }));

  return (
    <>
      <FilterBar meta={meta} filters={filters} onChange={setFilters} />
      <Panel
        title="Brands"
        subtitle="Ranked by consideration among people shown each brand. NPS comes from each brand's own drivers."
        meta={funnel.data?.meta}
        loading={funnel.isFetching || nps.isFetching}
        error={funnel.error || nps.error}
        table={{
          columns: ["Rank", "Brand", "Aware %", "Consider %", "Prefer %", "NPS", "Drivers"],
          rows: rows.map((r) => [r.rank, r.name, r.aware_pct, r.considered_pct, r.preferred_pct, r.owners?.nps ?? null, r.owners?.n ?? 0]),
        }}
      >
        <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {rows.map((row) => (
            <li key={row.brand}>
              <a
                {...linkProps(`/brands/${row.brand}${query ? `?${query}` : ""}`)}
                className="block rounded-lg border border-slate-200 p-3 hover:border-indigo-400 hover:bg-indigo-50/40 dark:border-zinc-800 dark:hover:border-indigo-500 dark:hover:bg-indigo-950/30"
              >
                <div className="flex items-baseline gap-2">
                  <span className="muted w-6 text-xs tabular-nums">#{row.rank}</span>
                  <span className="mr-auto font-medium">{row.name}</span>
                  {row.owners && <LowBaseBadge n={row.owners.n} />}
                </div>
                <div className="mt-2 flex gap-4 text-sm tabular-nums">
                  <span><span className="muted text-xs">Consider </span>{row.considered_pct}%</span>
                  <span><span className="muted text-xs">NPS </span>{row.owners?.nps ?? "–"}</span>
                </div>
                <div className="mt-2 h-1.5 rounded-full bg-slate-100 dark:bg-zinc-800">
                  <div className="h-1.5 rounded-full bg-indigo-500" style={{ width: `${row.considered_pct}%` }} />
                </div>
              </a>
            </li>
          ))}
        </ul>
        {funnel.data && rows.length === 0 && <p className="muted text-sm">Nobody matches these filters.</p>}
      </Panel>
    </>
  );
}
