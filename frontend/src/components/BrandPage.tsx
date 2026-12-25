import { useChartTheme } from "../chartTheme";
import { ApiError } from "../api";
import { buildQuery } from "../filters";
import { useAnnotations, useApi, useConfidence, useDebounced, useLabels, useUrlFilters, useWatchlist } from "../hooks";
import { linkProps, useLocation, useSetParams } from "../router";
import type { BrandPage as BrandPageData, Envelope, Meta, NpsTrendRow } from "../types";
import { DIMENSIONS } from "../dimensions";
import { FilterBar } from "./FilterBar";
import { FunnelTrendChart } from "./FunnelTrendChart";
import { SignificantBadge } from "./LowBaseBadge";
import { NotesPanel } from "./NotesPanel";
import { OwnerQuotes } from "./OwnerQuotes";
import { NpsTrendChart } from "./NpsTrendChart";
import { OwnersPanel } from "./OwnersPanel";
import { Panel } from "./Panel";
import { ProfileChart } from "./ProfileChart";
import { ScrollArea } from "./ScrollArea";
import { UnderTheHood } from "./UnderTheHood";

/** One brand: its funnel and NPS over time, who drives it, and what changed. */
export function BrandPage({ meta, slug }: { meta: Meta; slug: string }) {
  const theme = useChartTheme();
  const { params } = useLocation();
  const setParams = useSetParams();
  const [filters, setFilters] = useUrlFilters(meta);
  const debounced = useDebounced(filters);
  const query = buildQuery(debounced);
  const { label, brandName } = useLabels(meta);
  const page = useApi<BrandPageData>(`/api/brands/${slug}/${query ? `?${query}` : ""}`);
  const by = DIMENSIONS.find((d) => d.value === params.get("by")) ?? DIMENSIONS[3];
  const { brands: watched, watch, unwatch } = useWatchlist();
  const watching = watched.includes(slug);
  const annotations = useAnnotations(slug);
  const confidence = useConfidence();
  // A rival's NPS line on the same chart: ?vs=<slug>.
  const rawRival = params.get("vs") ?? "";
  const rival = rawRival !== slug && meta.brands.some((b) => b.slug === rawRival) ? rawRival : "";
  const rivalTrend = useApi<Envelope<NpsTrendRow>>(
    rival ? `/api/metrics/nps-trend/?${buildQuery(debounced, { brands: rival })}` : null,
  );
  const notes = annotations.notes;

  if (page.error instanceof ApiError && page.error.status === 404) {
    return (
      <div className="card text-sm">
        <h1 className="sr-only">Brand not found</h1>
        No brand called “{slug}”. <a {...linkProps("/brands")} className="link-inline">See all brands</a>
      </div>
    );
  }
  const data = page.data;
  const name = data?.brand.name ?? meta.brands.find((b) => b.slug === slug)?.name ?? slug;

  // Every statistically significant month-on-month move, newest first.
  const changes = data
    ? [
        ...data.funnel_trend.data
          .filter((r) => r.significant)
          .map((r) => ({ wave: r.wave, vs: r.vs_wave, what: "Consideration", change: r.change!, unit: " pts", to: `${r.considered_pct}%` })),
        ...data.nps_trend.data
          .filter((r) => r.significant)
          .map((r) => ({ wave: r.wave, vs: r.vs_wave, what: "NPS", change: r.change!, unit: "", to: String(r.nps) })),
      ].sort((a, b) => b.wave.localeCompare(a.wave))
    : [];
  // This brand's months, then the rival's when one is picked: the chart and its table show the same rows.
  const npsRows = data ? [...data.nps_trend.data, ...(rival ? rivalTrend.data?.data ?? [] : [])] : [];
  const latest = data?.funnel_trend.data.at(-1);
  const latestNps = data?.nps_trend.data.at(-1);
  const profile = data?.profile.data.filter((r) => r.dimension === by.value) ?? [];

  return (
    <>
      <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
        <div className="mr-auto">
          <a {...linkProps(`/brands${query ? `?${query}` : ""}`)} className="link text-xs print:hidden">← All brands</a>
          <h1 className="text-2xl font-semibold">{name}</h1>
          <p className="muted hidden text-xs print:block">
            Sukat brand report · {describeFilters(query)} · printed {new Date().toLocaleDateString()}
          </p>
          <div className="mt-2 flex gap-2 print:hidden">
            <button
              type="button"
              onClick={() => (watching ? unwatch : watch).mutate(slug)}
              disabled={watch.isPending || unwatch.isPending}
              className={`chip ${watching ? "chip-on" : "chip-off"}`}
              title="Get an alert when this brand's consideration or NPS changes significantly"
            >
              {watching ? "★ Watching" : "☆ Watch"}
            </button>
            <button type="button" onClick={() => window.print()} className="chip chip-off">
              Print / PDF
            </button>
            <a {...linkProps(`/versus?a=${slug}${rival ? `&b=${rival}` : ""}${query ? `&${query}` : ""}`)} className="chip chip-off">
              Head to head
            </a>
          </div>
        </div>
        {data && (
          <dl className="flex gap-6 text-sm tabular-nums">
            <Stat term="Consideration" value={latest ? `${latest.considered_pct}%` : "–"} note={latest?.wave} />
            <Stat term="NPS" value={latestNps?.nps ?? "–"} note={latestNps?.wave} />
            <Stat term="Consideration rank" value={data.rank.consideration ? `#${data.rank.consideration}` : "–"} note={`of ${data.rank.of}`} />
            <Stat term="NPS rank" value={data.rank.nps ? `#${data.rank.nps}` : "–"} note={`of ${data.rank.of}`} />
          </dl>
        )}
      </div>

      <FilterBar meta={meta} filters={filters} onChange={setFilters} showRolling />
      <UnderTheHood
        metas={[
          ["Funnel by month", data?.funnel_trend.meta],
          ["NPS by month", data?.nps_trend.meta],
          ["Drivers", data?.profile.meta],
          ["Owners", data?.owners.meta],
        ]}
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          title="Funnel by month"
          subtitle={`Of the people shown ${name}: aware, would consider, prefer`}
          meta={data?.funnel_trend.meta}
          loading={page.isFetching}
          error={page.error}
          table={
            data && {
              columns: ["Wave", "Shown", "Aware %", "Consider %", "Consider ± (pts)", "Prefer %", "Change (pts)", "Significant"],
              rows: data.funnel_trend.data.map((r) => [r.wave, r.shown, r.aware_pct, r.considered_pct, r.considered_moe ?? null, r.preferred_pct, r.change ?? null, r.significant ? "yes" : ""]),
            }
          }
        >
          {data && (data.funnel_trend.data.length ? <FunnelTrendChart rows={data.funnel_trend.data} notes={notes} /> : <Empty />)}
        </Panel>

        <Panel
          title="NPS by month"
          subtitle={`How likely ${name} drivers are to recommend it (−100 to +100)`}
          meta={data?.nps_trend.meta}
          loading={page.isFetching || rivalTrend.isFetching}
          controls={
            <select
              className="select print:hidden"
              aria-label="Compare with another brand"
              value={rival}
              onChange={(e) => setParams({ vs: e.target.value || undefined })}
            >
              <option value="">Compare with…</option>
              {meta.brands.filter((b) => b.slug !== slug).map((b) => <option key={b.slug} value={b.slug}>vs {b.name}</option>)}
            </select>
          }
          error={page.error ?? rivalTrend.error}
          table={
            data && {
              columns: ["Wave", "Brand", "NPS", "±", "n", "Change", "Significant"],
              rows: npsRows.map((r) => [r.wave, brandName(r.brand), r.nps, r.moe ?? null, r.n, r.change ?? null, r.significant ? "yes" : ""]),
            }
          }
        >
          {data &&
            (data.nps_trend.data.length ? (
              <NpsTrendChart
                rows={npsRows}
                brands={rival ? [slug, rival] : [slug]}
                colors={{ [slug]: theme.series[0], [rival]: theme.series[1] }}
                brandName={brandName}
                notes={notes}
                band
              />
            ) : (
              <Empty />
            ))}
        </Panel>

        <Panel
          title="Who drives it"
          subtitle={`Share of ${name} drivers in each group, against everyone matching the filters`}
          meta={data?.profile.meta}
          loading={page.isFetching}
          error={page.error}
          controls={
            <div className="flex flex-wrap gap-1">
              {DIMENSIONS.map((d) => (
                <button
                  key={d.value}
                  type="button"
                  aria-pressed={d.value === by.value}
                  onClick={() => setParams({ by: d.value })}
                  className={`chip ${d.value === by.value ? "chip-on" : "chip-off"}`}
                >
                  {d.label}
                </button>
              ))}
            </div>
          }
          table={
            data && {
              columns: [by.label, "Drivers %", "Everyone %", "Drivers (n)"],
              rows: profile.map((r) => [label(by.metaKey, r.segment), r.drivers_pct, r.market_pct, r.n]),
            }
          }
        >
          {data && (data.profile.meta.n ? <ProfileChart rows={profile} label={(s) => label(by.metaKey, s)} brandName={name} /> : <Empty />)}
        </Panel>

        <OwnersPanel owners={data?.owners} name={name} loading={page.isFetching} error={page.error} />

        <Panel className="lg:col-span-2" title="What changed" subtitle={`Month-on-month moves that are statistically significant (${confidence}%)`} loading={page.isFetching} error={page.error}>
          {changes.length === 0 ? (
            <p className="muted text-sm">
              {data ? "No significant month-on-month changes under these filters." : "Loading…"}
            </p>
          ) : (
            <ScrollArea label="Significant changes" className="max-h-72 overflow-auto">
              <ul className="space-y-2 text-sm">
                {changes.map((c) => (
                  <li key={`${c.what}-${c.wave}`} className="flex flex-wrap items-center gap-2">
                    <span className="muted w-16 tabular-nums">{c.wave}</span>
                    <span className="font-medium">{c.what}</span>
                    <SignificantBadge value={c.change} unit={c.unit} />
                    <span className="muted">to {c.to}, vs {c.vs}</span>
                  </li>
                ))}
              </ul>
            </ScrollArea>
          )}
        </Panel>

        <OwnerQuotes meta={meta} slug={slug} name={name} filters={debounced} />

        <NotesPanel name={name} slug={slug} waves={meta.waves} notes={annotations} />
      </div>
    </>
  );
}

function Stat({ term, value, note }: { term: string; value: string | number; note?: string }) {
  return (
    <div>
      <dt className="muted text-xs">{term}</dt>
      <dd className="text-lg font-semibold">
        {value} {note && <span className="muted text-xs font-normal">{note}</span>}
      </dd>
    </div>
  );
}

function Empty() {
  return <p className="muted text-sm">Nobody matches these filters.</p>;
}

/** The filters behind a printed report, in a few words. */
function describeFilters(query: string): string {
  if (!query) return "everyone, all months";
  return decodeURIComponent(query).replace(/&/g, " · ").replace(/=/g, ": ").replace(/_/g, " ");
}
