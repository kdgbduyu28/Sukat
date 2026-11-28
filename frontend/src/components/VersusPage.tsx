import { useChartTheme } from "../chartTheme";
import { buildQuery } from "../filters";
import { useApi, useDebounced, useLabels, useUrlFilters } from "../hooks";
import { DIMENSIONS } from "../dimensions";
import { linkProps, useLocation, useSetParams } from "../router";
import type { BrandPage, Meta, NpsTrendRow, Switching } from "../types";
import { FilterBar } from "./FilterBar";
import { NpsTrendChart } from "./NpsTrendChart";
import { Panel } from "./Panel";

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

  const BrandSelect = ({ which, value, other }: { which: "a" | "b"; value: string; other: string }) => (
    <select
      className="select text-base font-semibold"
      aria-label={which === "a" ? "First brand" : "Second brand"}
      value={value}
      onChange={(e) => setParams({ [which]: e.target.value })}
    >
      {meta.brands.filter((x) => x.slug !== other).map((x) => <option key={x.slug} value={x.slug}>{x.name}</option>)}
    </select>
  );

  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="sr-only">Head to head</h1>
        <span className="inline-block h-3 w-3 rounded-full" style={{ background: colors[a] }} aria-hidden />
        <BrandSelect which="a" value={a} other={b} />
        <button type="button" className="chip chip-off" onClick={() => setParams({ a: b, b: a })} aria-label="Swap brands">
          ⇄
        </button>
        <span className="inline-block h-3 w-3 rounded-full" style={{ background: colors[b] }} aria-hidden />
        <BrandSelect which="b" value={b} other={a} />
      </div>
      <FilterBar meta={meta} filters={filters} onChange={setFilters} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          className="lg:col-span-2"
          title="Scorecard"
          subtitle="Same filters for both. The two brands are rated by many of the same people, so gaps here aren't significance-tested."
          loading={loading || switching.isFetching}
          error={pageA.error ?? pageB.error}
          table={{ columns: ["Measure", name(a), name(b)], rows: scorecard }}
        >
          <div className="overflow-x-auto">
            <table className="w-full text-sm tabular-nums">
              <thead className="text-xs">
                <tr>
                  <th className="muted p-2 text-left font-medium">Measure</th>
                  <th className="p-2 text-right font-semibold"><a {...linkProps(`/brands/${a}`)} className="hover:underline">{name(a)}</a></th>
                  <th className="p-2 text-right font-semibold"><a {...linkProps(`/brands/${b}`)} className="hover:underline">{name(b)}</a></th>
                </tr>
              </thead>
              <tbody>
                {scorecard.map(([measure, x, y]) => (
                  <tr key={measure} className="border-t border-slate-200 dark:border-zinc-800">
                    <td className="p-2">{measure}</td>
                    <td className={`p-2 text-right ${better(x, y, measure) ? "font-semibold" : ""}`}>{x}</td>
                    <td className={`p-2 text-right ${better(y, x, measure) ? "font-semibold" : ""}`}>{y}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel title="Consideration by month" subtitle="% of people shown each brand who'd consider it" loading={loading}>
          {consideration.length ? (
            <NpsTrendChart rows={consideration} brands={[a, b]} colors={colors} brandName={name} />
          ) : (
            <p className="muted text-sm">Nobody matches these filters.</p>
          )}
        </Panel>
        <Panel title="NPS by month" subtitle="From each brand's own drivers" loading={loading}>
          {nps.length ? (
            <NpsTrendChart rows={nps} brands={[a, b]} colors={colors} brandName={name} />
          ) : (
            <p className="muted text-sm">Nobody matches these filters.</p>
          )}
        </Panel>

        <Panel
          className="lg:col-span-2"
          title="Who drives them"
          subtitle="Share of each brand's drivers in each group"
          loading={loading}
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
                <h3 className="muted mb-1 text-xs font-semibold uppercase tracking-wide">{d.label}</h3>
                <ul className="space-y-1 text-sm">
                  {(pageA.data?.profile.data ?? [])
                    .filter((r) => r.dimension === d.value)
                    .map((r) => {
                      const other = pageB.data?.profile.data.find((x) => x.dimension === r.dimension && x.segment === r.segment);
                      return (
                        <li key={r.segment} className="grid grid-cols-[1fr_3rem_3rem] gap-2 tabular-nums">
                          <span className="truncate">{label(d.metaKey, r.segment)}</span>
                          <span className="text-right" style={{ color: colors[a] }}>{r.drivers_pct}%</span>
                          <span className="text-right" style={{ color: colors[b] }}>{other?.drivers_pct ?? "–"}%</span>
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
