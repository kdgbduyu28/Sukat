import { useRef } from "react";
import { useChartTheme } from "../chartTheme";
import { buildQuery } from "../filters";
import { useApi, useDebounced, useLabels, useMarketNotes, useUrlFilters } from "../hooks";
import { navigate, useLocation, useSetParams } from "../router";
import type { BreakdownRow, Envelope, FunnelRow, Meta, NpsTrendRow } from "../types";
import { BreakdownChart } from "./BreakdownChart";
import { FilterBar } from "./FilterBar";
import { FunnelChart } from "./FunnelChart";
import { MoversPanel } from "./MoversPanel";
import { NoteKey } from "./noteLines";
import { NpsTrendChart } from "./NpsTrendChart";
import { Panel } from "./Panel";
import { RespondentsTable } from "./RespondentsTable";
import { UnderTheHood } from "./UnderTheHood";
import { DIMENSIONS } from "../dimensions";

const DEFAULT_TREND = "arden,velora,calder";

/**
 * The main dashboard. Everything it shows is in the address bar:
 *   filters (age_band=…), trend=brand,brand  metric= by= brand= (breakdown)
 *   source=raw (force the raw tables)
 */
export function Dashboard({ meta }: { meta: Meta }) {
  const theme = useChartTheme();
  const { params } = useLocation();
  const setParams = useSetParams();
  const [filters, setFilters] = useUrlFilters(meta);
  const debounced = useDebounced(filters);
  const { label, brandName } = useLabels(meta);
  const brandSlugs = meta.brands.map((b) => b.slug);

  const forceRaw = params.get("source") === "raw";
  const source = forceRaw ? "raw" : undefined;

  // Trend brands sit in fixed colour slots ("arden,,calder" keeps Calder
  // third), so removing one brand never repaints the others.
  const slots = (params.get("trend") ?? DEFAULT_TREND)
    .split(",")
    .slice(0, theme.series.length)
    .map((slug) => (brandSlugs.includes(slug) ? slug : null));
  const trendBrands = slots.filter((s): s is string => Boolean(s));
  const setSlots = (next: (string | null)[]) => setParams({ trend: next.map((s) => s ?? "").join(",") || "," });
  const colors = Object.fromEntries(slots.map((brand, i) => [brand ?? `empty-${i}`, theme.series[i]]));
  const addBrand = useRef<HTMLSelectElement>(null);
  const marketNotes = useMarketNotes();
  const trend = useApi<Envelope<NpsTrendRow>>(
    trendBrands.length
      ? `/api/metrics/nps-trend/?${buildQuery(debounced, { source, brands: trendBrands.join(",") })}`
      : null,
  );

  const funnel = useApi<Envelope<FunnelRow>>(`/api/metrics/funnel/?${buildQuery(debounced, { source })}`);

  const metric = params.get("metric") === "nps" ? "nps" : "consideration";
  const by = DIMENSIONS.some((d) => d.value === params.get("by")) ? params.get("by")! : "age_band";
  const rawBrand = params.get("brand") ?? "";
  const breakdownBrand = brandSlugs.includes(rawBrand) ? rawBrand : metric === "nps" ? "" : "velora";
  const breakdown = useApi<Envelope<BreakdownRow>>(
    `/api/metrics/breakdown/?${buildQuery(debounced, { source, metric, by, brand: breakdownBrand || undefined })}`,
  );
  const dimension = DIMENSIONS.find((d) => d.value === by)!;
  const breakdownTitle =
    metric === "consideration"
      ? `% of people shown ${brandName(breakdownBrand)} who would consider it, by ${dimension.label.toLowerCase()}`
      : `NPS ${breakdownBrand ? `of ${brandName(breakdownBrand)} drivers ` : ""}by ${dimension.label.toLowerCase()}`;
  const toBrand = (slug: string) => navigate(`/brands/${slug}?${buildQuery(filters)}`);

  return (
    <>
      <FilterBar meta={meta} filters={filters} onChange={setFilters} showRolling />
      <UnderTheHood
        metas={[
          ["NPS trend", trend.data?.meta],
          ["Funnel", funnel.data?.meta],
          ["Breakdown", breakdown.data?.meta],
        ]}
        forceRaw={forceRaw}
        onForceRaw={(on) => setParams({ source: on ? "raw" : undefined })}
      />
      <MoversPanel query={buildQuery(debounced)} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          title="NPS by month"
          subtitle="Net Promoter Score of each brand's own drivers (−100 to +100)"
          meta={trend.data?.meta}
          loading={trend.isFetching}
          error={trend.error}
          controls={
            <>
              {slots.map((brand, i) =>
                brand ? (
                  <button
                    key={brand}
                    type="button"
                    onClick={() => {
                      setSlots(slots.map((s, j) => (j === i ? null : s)));
                      // This button is about to go; the menu that adds a brand back always follows it.
                      requestAnimationFrame(() => addBrand.current?.focus());
                    }}
                    className="chip chip-off flex items-center gap-1.5"
                    title="Remove from chart"
                  >
                    <span className="h-2.5 w-2.5 rounded-full" style={{ background: theme.series[i] }} />
                    {brandName(brand)} <span aria-hidden>×</span>
                    <span className="sr-only">remove from chart</span>
                  </button>
                ) : null,
              )}
              {trendBrands.length < theme.series.length && (
                <select
                  ref={addBrand}
                  className="select"
                  value=""
                  aria-label="Add a brand to the chart"
                  onChange={(e) => {
                    const free = slots.indexOf(null);
                    const next = [...slots];
                    if (free === -1) next.push(e.target.value);
                    else next[free] = e.target.value;
                    setSlots(next);
                  }}
                >
                  <option value="">Add brand…</option>
                  {meta.brands
                    .filter((b) => !trendBrands.includes(b.slug))
                    .map((b) => (
                      <option key={b.slug} value={b.slug}>{b.name}</option>
                    ))}
                </select>
              )}
            </>
          }
          table={
            trend.data && {
              columns: ["Wave", "Brand", "NPS", "n", "Change", "Significant"],
              rows: trend.data.data.map((r) => [r.wave, brandName(r.brand), r.nps, r.n, r.change ?? null, r.significant ? "yes" : ""]),
            }
          }
        >
          {trendBrands.length === 0 ? (
            <p className="muted text-sm">Add a brand to see its trend.</p>
          ) : trend.data && trend.data.data.length === 0 ? (
            <p className="muted text-sm">Nobody who drives these brands matches the filters.</p>
          ) : (
            trend.data && (
              <>
                <NpsTrendChart rows={trend.data.data} brands={trendBrands} colors={colors} brandName={brandName} notes={marketNotes} />
                <NoteKey notes={marketNotes} />
              </>
            )
          )}
        </Panel>

        <Panel
          title="Breakdown"
          subtitle={breakdownTitle}
          meta={breakdown.data?.meta}
          loading={breakdown.isFetching}
          error={breakdown.error}
          controls={
            <>
              <select className="select" aria-label="Metric" value={metric} onChange={(e) => setParams({ metric: e.target.value === "nps" ? "nps" : undefined })}>
                <option value="consideration">Consideration</option>
                <option value="nps">NPS</option>
              </select>
              <select className="select" aria-label="Split by" value={by} onChange={(e) => setParams({ by: e.target.value === "age_band" ? undefined : e.target.value })}>
                {DIMENSIONS.map((d) => <option key={d.value} value={d.value}>by {d.label}</option>)}
              </select>
              <select className="select" aria-label="Brand" value={breakdownBrand} onChange={(e) => setParams({ brand: e.target.value || undefined })}>
                {metric === "nps" && <option value="">All brands</option>}
                {meta.brands.map((b) => <option key={b.slug} value={b.slug}>{b.name}</option>)}
              </select>
            </>
          }
          table={
            breakdown.data && {
              columns: [dimension.label, metric === "nps" ? "NPS" : "Consider %", "n"],
              rows: breakdown.data.data.map((r) => [label(dimension.metaKey, r.segment), r.value, r.n]),
            }
          }
        >
          {breakdown.data && (
            <BreakdownChart rows={breakdown.data.data} label={(segment) => label(dimension.metaKey, segment)} unit={metric === "nps" ? "" : "%"} what={breakdownTitle} />
          )}
        </Panel>
      </div>

      <Panel
        title="Brand funnel"
        subtitle="Of the people shown each brand: % aware, % who would consider it, % who prefer it. Click a brand for its page."
        meta={funnel.data?.meta}
        loading={funnel.isFetching}
        error={funnel.error}
        table={
          funnel.data && {
            columns: ["Brand", "Shown", "Aware %", "Consider %", "Prefer %"],
            rows: funnel.data.data.map((r) => [r.name, r.shown, r.aware_pct, r.considered_pct, r.preferred_pct]),
            links: funnel.data.data.map((r) => `/brands/${r.brand}?${buildQuery(filters)}`),
          }
        }
      >
        {funnel.data &&
          (funnel.data.data.length > 0 ? (
            <FunnelChart rows={funnel.data.data} onBrand={toBrand} />
          ) : (
            <p className="muted text-sm">Nobody matches these filters.</p>
          ))}
      </Panel>

      <RespondentsTable query={buildQuery(debounced)} label={label} />
    </>
  );
}
