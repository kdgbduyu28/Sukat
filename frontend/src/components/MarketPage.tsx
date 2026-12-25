import { buildQuery } from "../filters";
import { useApi, useDebounced, useLabels, useUrlFilters } from "../hooks";
import type { Envelope, Meta, ShareRow } from "../types";
import { FilterBar } from "./FilterBar";
import { SignificantBadge } from "./LowBaseBadge";
import { Panel } from "./Panel";
import { ShareChart } from "./ShareChart";
import { UnderTheHood } from "./UnderTheHood";

/** Who drives what, and on what fuel, month by month. */
export function MarketPage({ meta }: { meta: Meta }) {
  const [filters, setFilters] = useUrlFilters(meta);
  const debounced = useDebounced({ ...filters, rolling: undefined });
  const brands = useApi<Envelope<ShareRow>>(`/api/metrics/share-trend/?${buildQuery(debounced, { by: "current_brand" })}`);
  const fuels = useApi<Envelope<ShareRow>>(`/api/metrics/share-trend/?${buildQuery(debounced, { by: "fuel_type" })}`);
  const { label, brandName } = useLabels(meta);

  return (
    <>
      <FilterBar meta={meta} filters={filters} onChange={setFilters} />
      <UnderTheHood metas={[["Brand shares", brands.data?.meta], ["Fuel mix", fuels.data?.meta]]} />
      <div className="grid gap-4 lg:grid-cols-2">
        <SharePanel
          title="Who drives what"
          subtitle="Share of respondents by the brand of their main car: the five biggest brands"
          lines
          result={brands}
          label={brandName}
        />
        <SharePanel
          title="Fuel mix"
          subtitle="Share of respondents by what their main car runs on"
          result={fuels}
          label={(v) => label("fuel_types", v)}
        />
      </div>
    </>
  );
}

function SharePanel({
  title,
  subtitle,
  result,
  label,
  lines = false,
}: {
  title: string;
  subtitle: string;
  lines?: boolean;
  result: ReturnType<typeof useApi<Envelope<ShareRow>>>;
  label: (value: string) => string;
}) {
  const rows = result.data?.data ?? [];
  const latest = rows.at(-1)?.wave;
  const current = rows.filter((r) => r.wave === latest).sort((a, b) => b.share_pct - a.share_pct);
  return (
    <Panel
      title={title}
      subtitle={subtitle}
      meta={result.data?.meta}
      loading={result.isFetching}
      error={result.error}
      table={{
        columns: ["Wave", "Group", "Share %", "n", "Change (pts)", "Significant"],
        rows: rows.map((r) => [r.wave, label(r.value), r.share_pct, r.n, r.change ?? null, r.significant ? "yes" : ""]),
      }}
    >
      {rows.length > 0 && <ShareChart rows={rows} label={label} lines={lines} />}
      {result.data && rows.length === 0 && <p className="muted text-sm">Nobody matches these filters.</p>}
      {latest && (
        <>
          <h3 className="muted mt-3 text-xs font-semibold uppercase tracking-wide">{latest}, against the month before</h3>
          <ul className="mt-1 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
            {current.map((r) => (
              <li key={r.value} className="flex items-center gap-2 tabular-nums">
                <span className="mr-auto truncate">{label(r.value)}</span>
                <span className="font-semibold">{r.share_pct}%</span>
                {r.significant && r.change != null ? (
                  <SignificantBadge value={r.change} unit=" pts" />
                ) : (
                  <span className="muted w-14 text-right text-xs">{r.change == null ? "" : `${r.change > 0 ? "+" : ""}${r.change}`}</span>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </Panel>
  );
}
