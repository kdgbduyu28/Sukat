import { buildQuery, confidenceOf, filtersFromParams } from "../filters";
import { useApi, useDebounced } from "../hooks";
import { useLocation, useSetParams } from "../router";
import type { CompareResponse, Filters, Meta } from "../types";
import { CompareChart } from "./CompareChart";
import { ConfidenceSelect, FilterBar, WeightingSwitch } from "./FilterBar";
import { LowBaseBadge, SignificantBadge } from "./LowBaseBadge";
import { Panel } from "./Panel";
import { ScrollArea } from "./ScrollArea";

// Ready-made comparisons, so a first-time visitor sees something at once.
// Built with URLSearchParams so "65+" is encoded (a bare "+" means a space).
const preset = (label: string, a: Record<string, string>, b: Record<string, string>) => ({
  label,
  a: new URLSearchParams(a).toString(),
  b: new URLSearchParams(b).toString(),
});
const PRESETS = [
  preset("Under 35 vs 55+", { age_band: "18-24,25-34" }, { age_band: "55-64,65+" }),
  preset("Electric vs petrol drivers", { fuel_type: "electric" }, { fuel_type: "petrol" }),
  preset("London vs Scotland", { region: "london" }, { region: "scotland" }),
  preset("Last 6 months vs the 6 before", { wave_from: "2026-06" }, { wave_from: "2025-12", wave_to: "2026-05" }),
];

/**
 * Two groups of people side by side. The URL holds each group's filters as
 * a query string of its own: /compare?a=age_band%3D18-24&b=age_band%3D65%2B
 */
export function ComparePage({ meta }: { meta: Meta }) {
  const { params } = useLocation();
  const setParams = useSetParams();
  const hasGroups = params.has("a") || params.has("b");
  const rawA = hasGroups ? params.get("a") ?? "" : PRESETS[0].a;
  const rawB = hasGroups ? params.get("b") ?? "" : PRESETS[0].b;
  const groupA = filtersFromParams(new URLSearchParams(rawA), meta);
  const groupB = filtersFromParams(new URLSearchParams(rawB), meta);
  // Weighting and the confidence level apply to both groups, so they live outside them.
  const weighted = params.get("weighted") === "true";
  const confidence = confidenceOf(params);
  const setGroup = (key: "a" | "b") => (next: Filters) =>
    setParams({ a: buildQuery(key === "a" ? next : groupA), b: buildQuery(key === "b" ? next : groupB) });

  const request = useDebounced(
    `?${new URLSearchParams({ a: buildQuery(groupA), b: buildQuery(groupB), ...(weighted ? { weighted: "true" } : {}), ...(confidence !== 95 ? { confidence: String(confidence) } : {}) })}`,
  );
  const result = useApi<CompareResponse>(`/api/compare/${request}`);
  const rows = result.data?.data ?? [];
  const significant = rows.filter((r) => r.consider_significant || r.nps_significant).length;

  return (
    <>
      <div className="card flex flex-wrap items-center gap-2 text-sm">
        <span className="muted mr-1 text-xs font-medium uppercase tracking-wide">Try</span>
        {PRESETS.map((p) => {
          const on = p.a === rawA && p.b === rawB;
          return (
            <button
              key={p.label}
              type="button"
              aria-pressed={on}
              onClick={() => setParams({ a: p.a, b: p.b })}
              className={`chip ${on ? "chip-on" : "chip-off"}`}
            >
              {p.label}
            </button>
          );
        })}
        <span className="ml-auto flex items-center gap-3">
          <WeightingSwitch on={weighted} onChange={(on) => setParams({ weighted: on ? "true" : undefined })} />
          <ConfidenceSelect value={confidence} onChange={(level) => setParams({ confidence: level === 95 ? undefined : String(level) })} />
        </span>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <GroupCard title="Group A" tone="bg-[#2a78d6]" meta={meta} filters={groupA} onChange={setGroup("a")} n={result.data?.meta.a.n} />
        <GroupCard title="Group B" tone="bg-[#eb6834]" meta={meta} filters={groupB} onChange={setGroup("b")} n={result.data?.meta.b.n} />
      </div>

      <div className="grid gap-4 xl:grid-cols-5">
        <Panel
          className="xl:col-span-2"
          title="Consideration, A against B"
          subtitle="% of people shown each brand who would consider it. ● marks a significant difference."
          loading={result.isFetching}
          error={result.error}
          table={{
            columns: ["Brand", "Consider A %", "Consider B %", "Significant"],
            rows: rows.map((r) => [r.name, r.a.considered_pct, r.b.considered_pct, r.consider_significant ? "yes" : ""]),
          }}
        >
          {rows.length > 0 && <CompareChart rows={rows} />}
        </Panel>
        <Panel
          className="xl:col-span-3"
          title="Differences"
          subtitle={`A minus B for every brand, biggest consideration gap first. ${significant} of ${rows.length} brands differ significantly (${confidence}%).`}
          loading={result.isFetching}
          error={result.error}
          table={{
            columns: ["Brand", "Consider A %", "Consider B %", "Consider diff (pts)", "Consider significant", "NPS A", "NPS B", "NPS diff", "NPS significant"],
            rows: rows.map((r) => [
              r.name, r.a.considered_pct, r.b.considered_pct, r.consider_diff, r.consider_significant ? "yes" : "",
              r.a.nps, r.b.nps, r.nps_diff, r.nps_significant ? "yes" : "",
            ]),
          }}
        >
          <ScrollArea label="Differences by brand" className="overflow-x-auto">
            <table className="w-full whitespace-nowrap text-left text-sm tabular-nums">
              <thead className="muted text-xs uppercase">
                <tr>
                  <th scope="col" className="py-1 pr-3 font-medium">Brand</th>
                  <th scope="col" className="py-1 pr-3 font-medium">Consider A / B</th>
                  <th scope="col" className="py-1 pr-3 font-medium"><span className="sr-only">Consideration </span>Gap</th>
                  <th scope="col" className="py-1 pr-3 font-medium">NPS A / B</th>
                  <th scope="col" className="py-1 pr-3 font-medium"><span className="sr-only">NPS </span>Gap</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.brand} className="border-t border-slate-100 dark:border-zinc-800">
                    <th scope="row" className="py-1.5 pr-3 font-medium">{r.name}</th>
                    <td className="py-1.5 pr-3">{r.a.considered_pct}% / {r.b.considered_pct}%</td>
                    <td className="py-1.5 pr-3">
                      {r.consider_significant ? <SignificantBadge value={r.consider_diff} unit=" pts" /> : <span className="muted">{signed(r.consider_diff)}</span>}
                    </td>
                    <td className="py-1.5 pr-3">{r.a.nps ?? "–"} / {r.b.nps ?? "–"}</td>
                    <td className="py-1.5 pr-3">
                      {r.nps_diff === null ? (
                        <span className="muted">–</span>
                      ) : r.nps_significant ? (
                        <SignificantBadge value={r.nps_diff} />
                      ) : (
                        <span className="muted">{signed(r.nps_diff)}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollArea>
          <p className="muted mt-2 text-xs">
            Grey gaps could be noise from who happened to answer. Coloured ones pass a two-sided z test at {confidence}% with at
            least 50 people on each side.
          </p>
        </Panel>
      </div>
    </>
  );
}

function signed(value: number): string {
  return value > 0 ? `+${value}` : String(value);
}

function GroupCard(props: { title: string; tone: string; meta: Meta; filters: Filters; onChange: (f: Filters) => void; n?: number }) {
  const { title, tone, meta, filters, onChange, n } = props;
  const summary = describe(filters, meta);
  return (
    <div className="min-w-0 space-y-2">
      <div className="flex items-center gap-2 px-1 text-sm">
        <span className={`h-3 w-3 rounded-full ${tone}`} />
        <span className="font-semibold">{title}</span>
        <span className="muted truncate">{summary}</span>
        <span className="muted ml-auto whitespace-nowrap tabular-nums">{n !== undefined && `${n.toLocaleString()} people`}</span>
        {n !== undefined && <LowBaseBadge n={n} />}
      </div>
      <FilterBar meta={meta} filters={filters} onChange={onChange} title={`Edit ${title}`} startClosed showWeighting={false} />
    </div>
  );
}

/** "18–24, 25–34 · Electric" — a group in words. */
function describe(filters: Filters, meta: Meta): string {
  const names = (values: string[], options: { value: string; label: string }[]) =>
    values.map((v) => options.find((o) => o.value === v)?.label ?? v);
  const parts = [
    filters.waveFrom || filters.waveTo ? `${filters.waveFrom ?? meta.waves[0]} to ${filters.waveTo ?? meta.waves.at(-1)}` : "",
    names(filters.ageBands, meta.age_bands).join(", "),
    names(filters.genders, meta.genders).join(", "),
    names(filters.regions, meta.regions).join(", "),
    names(filters.fuelTypes, meta.fuel_types).join(", "),
    names(filters.currentBrands, meta.brands.map((b) => ({ value: b.slug, label: `${b.name} drivers` }))).join(", "),
  ].filter(Boolean);
  return parts.length ? parts.join(" · ") : "Everyone";
}
