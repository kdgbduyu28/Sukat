import { useChartTheme } from "../chartTheme";
import { buildQuery } from "../filters";
import { useApi, useDebounced, useLabels, useUrlFilters } from "../hooks";
import { DIMENSIONS } from "../dimensions";
import { linkProps, useLocation, useSetParams } from "../router";
import type { BrandPage, Meta, NpsTrendRow, Switching } from "../types";
import { FilterBar } from "./FilterBar";
import { NpsTrendChart } from "./NpsTrendChart";
import { Panel } from "./Panel";
import { ScrollArea } from "./ScrollArea";

/**
 * Two brands head to head: the same numbers as their brand pages, side by
 * side, plus how many of each one's owners would pick the other.
 * URL: a= b= plus the usual filters.
 *
 * No significance marks between the two brands: the same respondents rate
 * both, so the two numbers aren't independent samples, and the z tests used
 * elsewhere would overstate the evidence.
 */
export function VersusPage({ meta }: { meta: Meta }) {
  const theme = useChartTheme();
  const { params } = useLocation();
  const setParams = useSetParams();
  const [filters, setFilters] = useUrlFilters(meta);
  const debounced = useDebounced(filters);
  const { label } = useLabels(meta);
  const slugs = meta.brands.map((b) => b.slug);
  const pick = (key: string, fallback: string) => (slugs.includes(params.get(key) ?? "") ? params.get(key)! : fallback);
  const a = pick("a", "velora");
  let b = pick("b", "lumen");
  if (b === a) b = slugs.find((s) => s !== a)!;
  const query = buildQuery(debounced);
  const pageA = useApi<BrandPage>(`/api/brands/${a}/${query ? `?${query}` : ""}`);
  const pageB = useApi<BrandPage>(`/api/brands/${b}/${query ? `?${query}` : ""}`);
  const switching = useApi<Switching>(`/api/switching/?${buildQuery({ ...debounced, currentBrands: [], rolling: undefined })}`);
  const name = (slug: string) => meta.brands.find((x) => x.slug === slug)?.name ?? slug;
  const colors = { [a]: theme.series[0], [b]: theme.series[1] };
  const loading = pageA.isFetching || pageB.isFetching;

  const error = pageA.error ?? pageB.error;

  const cell = (current: string, preferred: string) =>
    switching.data?.cells.find((c) => c.current === current && c.preferred === preferred)?.value ?? null;
  const pct = (v: number | null | undefined) => (v == null ? "–" : `${v}%`);
  const last = <T,>(rows?: T[]) => rows?.at(-1);
  const owners = (page?: BrandPage) => page?.owners.data.find((r) => r.group === "drivers");

  const scorecard: [string, string | number, string | number][] = [
    ["Consideration (latest month)", pct(last(pageA.data?.funnel_trend.data)?.considered_pct), pct(last(pageB.data?.funnel_trend.data)?.considered_pct)],
    ["Awareness", pct(last(pageA.data?.funnel_trend.data)?.aware_pct), pct(last(pageB.data?.funnel_trend.data)?.aware_pct)],
    ["Preference", pct(last(pageA.data?.funnel_trend.data)?.preferred_pct), pct(last(pageB.data?.funnel_trend.data)?.preferred_pct)],
    ["NPS (latest month)", last(pageA.data?.nps_trend.data)?.nps ?? "–", last(pageB.data?.nps_trend.data)?.nps ?? "–"],
    ["Consideration rank", rank(pageA.data?.rank.consideration, pageA.data?.rank.of), rank(pageB.data?.rank.consideration, pageB.data?.rank.of)],
    ["NPS rank", rank(pageA.data?.rank.nps, pageA.data?.rank.of), rank(pageB.data?.rank.nps, pageB.data?.rank.of)],
    ["Owners' satisfaction (1–5)", owners(pageA.data)?.satisfaction ?? "–", owners(pageB.data)?.satisfaction ?? "–"],
    ["Owners buying within 6 months", pct(owners(pageA.data)?.in_market_pct), pct(owners(pageB.data)?.in_market_pct)],
    ["Loyalty (owners who prefer it)", pct(cell(a, a)), pct(cell(b, b))],
    [`Owners who'd prefer the other`, pct(cell(a, b)), pct(cell(b, a))],
  ];

  const consideration: NpsTrendRow[] = [pageA.data, pageB.data].flatMap((page) =>
    (page?.funnel_trend.data ?? []).map((r) => ({
      wave: r.wave,
      brand: page!.brand.slug,
      nps: r.considered_pct,
      n: r.shown,
      low_base: r.low_base,
      change: r.change,
      significant: r.significant,
      vs_wave: r.vs_wave,
    })),
  );
  const nps = [...(pageA.data?.nps_trend.data ?? []), ...(pageB.data?.nps_trend.data ?? [])];

  const trendTable = (column: string, rows: NpsTrendRow[]) => ({
    columns: ["Wave", "Brand", column, "n", "Change", "Significant"],
    rows: rows.map((r) => [r.wave, name(r.brand), r.nps, r.n, r.change ?? null, r.significant ? "yes" : ""]),
  });
  const empty = !loading && <p className="muted text-sm">Nobody matches these filters.</p>;

  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <span className="inline-block h-3 w-3 rounded-full" style={{ background: colors[a] }} aria-hidden />
        <BrandSelect label="First brand" brands={meta.brands} value={a} other={b} onChange={(slug) => setParams({ a: slug })} />
        <button type="button" className="chip chip-off" onClick={() => setParams({ a: b, b: a })} aria-label="Swap brands">
          ⇄
        </button>
        <span className="inline-block h-3 w-3 rounded-full" style={{ background: colors[b] }} aria-hidden />
        <BrandSelect label="Second brand" brands={meta.brands} value={b} other={a} onChange={(slug) => setParams({ b: slug })} />
      </div>
      <FilterBar meta={meta} filters={filters} onChange={setFilters} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          className="lg:col-span-2"
          title="Scorecard"
          subtitle="Same filters for both. The two brands are rated by many of the same people, so gaps here aren't significance-tested."
          loading={loading || switching.isFetching}
          error={error ?? switching.error}
          table={{ columns: ["Measure", name(a), name(b)], rows: scorecard }}
        >
          <ScrollArea label="Scorecard by brand" className="overflow-x-auto">
            <table className="w-full text-sm tabular-nums">
              <thead className="text-xs">
                <tr>
                  <th scope="col" className="muted p-2 text-left font-medium">Measure</th>
                  <th scope="col" className="p-2 text-right font-semibold"><a {...linkProps(`/brands/${a}`)} className="hover:underline">{name(a)}</a></th>
                  <th scope="col" className="p-2 text-right font-semibold"><a {...linkProps(`/brands/${b}`)} className="hover:underline">{name(b)}</a></th>
                </tr>
              </thead>
              <tbody>
                {scorecard.map(([measure, x, y]) => (
                  <tr key={measure} className="border-t border-slate-200 dark:border-zinc-800">
                    <th scope="row" className="p-2 text-left font-normal">{measure}</th>
                    <td className={`p-2 text-right ${better(x, y, measure) ? "font-semibold" : ""}`}>{x}</td>
                    <td className={`p-2 text-right ${better(y, x, measure) ? "font-semibold" : ""}`}>{y}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollArea>
        </Panel>

        <Panel title="Consideration by month" subtitle="% of people shown each brand who'd consider it" loading={loading} error={error} table={trendTable("Consider %", consideration)}>
          {consideration.length ? (
            <NpsTrendChart rows={consideration} what="consideration by month" unit="%" brands={[a, b]} colors={colors} brandName={name} />
          ) : (
            empty
          )}
        </Panel>
        <Panel title="NPS by month" subtitle="From each brand's own drivers" loading={loading} error={error} table={trendTable("NPS", nps)}>
          {nps.length ? (
            <NpsTrendChart rows={nps} brands={[a, b]} colors={colors} brandName={name} />
          ) : (
            empty
          )}
        </Panel>

        <Panel
          className="lg:col-span-2"
          title="Who drives them"
          subtitle="Share of each brand's drivers in each group"
          loading={loading}
          error={error}
          table={{
            columns: ["Question", "Group", `${name(a)} %`, `${name(b)} %`, "Everyone %"],
            rows: (pageA.data?.profile.data ?? []).map((r) => {
              const other = pageB.data?.profile.data.find((x) => x.dimension === r.dimension && x.segment === r.segment);
              return [r.dimension, r.segment, r.drivers_pct, other?.drivers_pct ?? null, r.market_pct];
            }),
          }}
        >
          <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-4">
            {DIMENSIONS.map((d) => (
              <div key={d.value}>
                <div className="mb-1 grid grid-cols-[1fr_3.5rem_3.5rem] items-end gap-2 text-xs">
                  <h3 className="muted font-semibold uppercase tracking-wide">{d.label}</h3>
                  {/* Which column is which, in words as well as colour. */}
                  {[a, b].map((slug) => (
                    <span key={slug} className="truncate border-b-2 text-right" style={{ borderColor: colors[slug] }} aria-hidden>
                      {name(slug)}
                    </span>
                  ))}
                </div>
                <ul className="space-y-1 text-sm">
                  {(pageA.data?.profile.data ?? [])
                    .filter((r) => r.dimension === d.value)
                    .map((r) => {
                      const other = pageB.data?.profile.data.find((x) => x.dimension === r.dimension && x.segment === r.segment);
                      return (
                        <li key={r.segment} className="grid grid-cols-[1fr_3.5rem_3.5rem] gap-2 tabular-nums">
                          <span className="truncate">{label(d.metaKey, r.segment)}</span>
                          <span className="text-right"><span className="sr-only">{name(a)} </span>{r.drivers_pct}%</span>
                          <span className="text-right"><span className="sr-only">{name(b)} </span>{other?.drivers_pct ?? "–"}%</span>
                        </li>
                      );
                    })}
                </ul>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </>
  );
}

/** Outside the page component: defined inside it, every redraw would replace the menu and drop its focus. */
function BrandSelect(props: { label: string; brands: Meta["brands"]; value: string; other: string; onChange: (slug: string) => void }) {
  const { label, brands, value, other, onChange } = props;
  return (
    <select className="select text-base font-semibold" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      {brands.filter((x) => x.slug !== other).map((x) => <option key={x.slug} value={x.slug}>{x.name}</option>)}
    </select>
  );
}

function rank(position: number | null | undefined, of: number | undefined): string {
  return position ? `#${position} of ${of}` : "–";
}

/** Bold the stronger side of a row; ranks are better when lower, "prefer the other" never bolds. */
function better(x: string | number, y: string | number, measure: string): boolean {
  if (measure.includes("other")) return false;
  const num = (v: string | number) => Number(String(v).replace(/[#%]/g, "").split(" ")[0]);
  const [p, q] = [num(x), num(y)];
  if (Number.isNaN(p) || Number.isNaN(q) || p === q) return false;
  return measure.includes("rank") ? p < q : p > q;
}
