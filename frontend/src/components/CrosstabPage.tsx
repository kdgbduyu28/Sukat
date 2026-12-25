import { buildQuery } from "../filters";
import { useApi, useConfidence, useDebounced, useUrlFilters } from "../hooks";
import { DIMENSIONS } from "../dimensions";
import { useLocation, useSetParams } from "../router";
import type { Crosstab, CrosstabCell, CrosstabMargin, Meta } from "../types";
import { FilterBar } from "./FilterBar";
import { Panel } from "./Panel";
import { ScrollArea } from "./ScrollArea";
import { SignificantMark } from "./SignificantMark";
import { UnderTheHood } from "./UnderTheHood";

const METRICS = [
  { value: "consideration", label: "Would consider", unit: "%" },
  { value: "aware", label: "Aware", unit: "%" },
  { value: "preference", label: "Prefer", unit: "%" },
  { value: "nps", label: "NPS", unit: "" },
] as const;

/**
 * A banner table: one metric with one question down the side and another
 * across. Cells are shaded by value and marked ▲/▼ when they differ
 * significantly from everyone else in the table.
 * URL: rows= cols= metric= brand= plus the usual filters.
 */
export function CrosstabPage({ meta }: { meta: Meta }) {
  const { params } = useLocation();
  const setParams = useSetParams();
  const [filters, setFilters] = useUrlFilters(meta);
  const debounced = useDebounced(filters);
  const confidence = useConfidence();

  const pick = (key: string, fallback: string) =>
    DIMENSIONS.some((d) => d.value === params.get(key)) ? params.get(key)! : fallback;
  const rows = pick("rows", "age_band");
  let cols = pick("cols", "region");
  if (cols === rows) cols = DIMENSIONS.find((d) => d.value !== rows)!.value;
  const metric = METRICS.find((m) => m.value === params.get("metric")) ?? METRICS[0];
  const slugs = meta.brands.map((b) => b.slug);
  const rawBrand = params.get("brand") ?? "";
  const brand = slugs.includes(rawBrand) ? rawBrand : metric.value === "nps" ? "" : "velora";
  const brandName = meta.brands.find((b) => b.slug === brand)?.name;

  const table = useApi<Crosstab>(
    `/api/crosstab/?${buildQuery(debounced, { rows, cols, metric: metric.value, brand: brand || undefined })}`,
  );
  const data = table.data;
  const cell = (r: string, c: string) => data?.cells.find((x) => x.row === r && x.col === c);
  const values = (data?.cells ?? []).filter((c) => c.value !== null && !c.low_base).map((c) => c.value!);
  const [low, high] = [Math.min(...values), Math.max(...values)];
  const rowLabel = DIMENSIONS.find((d) => d.value === rows)!.label;
  const colLabel = DIMENSIONS.find((d) => d.value === cols)!.label;

  const subtitle =
    metric.value === "nps"
      ? `NPS ${brandName ? `of ${brandName} drivers ` : "of every driver's own brand "}by ${rowLabel.toLowerCase()} and ${colLabel.toLowerCase()}`
      : `% of people shown ${brandName} who are ${metric.label.toLowerCase()}, by ${rowLabel.toLowerCase()} and ${colLabel.toLowerCase()}`;

  return (
    <>
      <FilterBar meta={meta} filters={filters} onChange={setFilters} />
      <UnderTheHood metas={[["Crosstab", data?.meta]]} />
      <Panel
        title="Crosstab"
        subtitle={subtitle}
        meta={data?.meta}
        loading={table.isFetching}
        error={table.error}
        controls={
          <>
            <label className="muted flex items-center gap-1 text-xs">
              Rows
              <select className="select" value={rows} onChange={(e) => setParams({ rows: e.target.value })}>
                {DIMENSIONS.map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
              </select>
            </label>
            <label className="muted flex items-center gap-1 text-xs">
              Columns
              <select className="select" value={cols} onChange={(e) => setParams({ cols: e.target.value })}>
                {DIMENSIONS.filter((d) => d.value !== rows).map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
              </select>
            </label>
            <select className="select" aria-label="Metric" value={metric.value} onChange={(e) => setParams({ metric: e.target.value })}>
              {METRICS.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
            </select>
            <select className="select" aria-label="Brand" value={brand} onChange={(e) => setParams({ brand: e.target.value || undefined })}>
              {metric.value === "nps" && <option value="">All brands</option>}
              {meta.brands.map((b) => <option key={b.slug} value={b.slug}>{b.name}</option>)}
            </select>
          </>
        }
        table={
          data && {
            columns: [rowLabel, ...data.cols.map((c) => c.label), "Total"],
            rows: [
              ...data.rows.map((r) => [
                r.label,
                ...data.cols.map((c) => cell(r.value, c.value)?.value ?? null),
                data.row_totals.find((t) => t.value === r.value)?.total ?? null,
              ]),
              ["Total", ...data.col_totals.map((t) => t.total), data.total.value],
            ],
          }
        }
      >
        {data && (
          <>
            <ScrollArea label="Crosstab table" className="overflow-x-auto">
              <table className="w-full border-separate border-spacing-0 text-sm tabular-nums">
                <thead>
                  <tr>
                    <th scope="col" className="muted sticky left-0 bg-white p-2 text-left text-xs font-medium dark:bg-zinc-900">
                      {rowLabel} ↓ · {colLabel} →
                    </th>
                    {data.cols.map((c) => (
                      <th key={c.value} scope="col" className="muted min-w-[4.5rem] p-2 text-right text-xs font-medium">{c.label}</th>
                    ))}
                    <th scope="col" className="p-2 text-right text-xs font-semibold">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {data.rows.map((r) => (
                    <tr key={r.value}>
                      <th scope="row" className="sticky left-0 whitespace-nowrap bg-white p-2 text-left font-medium dark:bg-zinc-900">{r.label}</th>
                      {data.cols.map((c) => (
                        <Cell key={c.value} cell={cell(r.value, c.value)} unit={metric.unit} low={low} high={high} />
                      ))}
                      <Margin margin={data.row_totals.find((t) => t.value === r.value)} unit={metric.unit} />
                    </tr>
                  ))}
                  <tr className="border-t">
                    <th scope="row" className="sticky left-0 bg-white p-2 text-left font-semibold dark:bg-zinc-900">Total</th>
                    {data.col_totals.map((t) => <Margin key={t.value} margin={t} unit={metric.unit} />)}
                    <td className="p-2 text-right font-semibold">
                      {data.total.value ?? "–"}
                      {data.total.value !== null && metric.unit}
                      <span className="muted block text-[10px] font-normal">n={data.total.n.toLocaleString()}</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </ScrollArea>
            <p className="muted mt-2 text-xs">
              Darker cells are higher. <span className="text-emerald-700 dark:text-emerald-400">▲</span> /{" "}
              <span className="text-orange-700 dark:text-orange-400">▼</span>: significantly higher or lower than everyone
              else in the table ({confidence}%). Faded cells rest on fewer than 50 people.
            </p>
          </>
        )}
      </Panel>
    </>
  );
}

function Cell({ cell, unit, low, high }: { cell?: CrosstabCell; unit: string; low: number; high: number }) {
  if (!cell || cell.value === null) return <td className="muted p-2 text-right">–</td>;
  const share = high > low ? (cell.value - low) / (high - low) : 0.5;
  const background = cell.low_base ? undefined : `rgba(79, 70, 229, ${(0.06 + share * 0.34).toFixed(2)})`;
  return (
    <td
      className={`p-2 text-right ${cell.low_base ? "muted italic" : ""}`}
      style={{ background }}
      title={`n=${cell.n.toLocaleString()}${cell.low_base ? " (low base)" : ""}`}
    >
      {cell.value}
      {unit}
      <SignificantMark sig={cell.sig} />
      {cell.low_base && <span className="sr-only"> (low base)</span>}
    </td>
  );
}

function Margin({ margin, unit }: { margin?: CrosstabMargin; unit: string }) {
  if (!margin || margin.total === null) return <td className="muted p-2 text-right">–</td>;
  return (
    <td className="p-2 text-right font-semibold" title={`n=${margin.n.toLocaleString()}`}>
      {margin.total}
      {unit}
      <SignificantMark sig={margin.sig} />
    </td>
  );
}
