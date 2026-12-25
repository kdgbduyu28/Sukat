import { buildQuery } from "../filters";
import { useApi, useConfidence, useDebounced, useUrlFilters } from "../hooks";
import { linkProps } from "../router";
import type { Meta, Switching, SwitchingCell } from "../types";
import { FilterBar } from "./FilterBar";
import { Panel } from "./Panel";
import { ScrollArea } from "./ScrollArea";
import { SignificantMark } from "./SignificantMark";
import { UnderTheHood } from "./UnderTheHood";

/**
 * Loyalty and switching: rows are the brand people drive, columns the brand
 * they'd choose next. The ringed diagonal is loyalty; a ▲ off the diagonal
 * shows where a brand's owners lean more than the rest of the market does,
 * the competitor most likely to win them.
 */
export function SwitchingPage({ meta }: { meta: Meta }) {
  const [filters, setFilters] = useUrlFilters(meta);
  const debounced = useDebounced(filters);
  const confidence = useConfidence();
  // Current brand is the rows here, so that filter doesn't apply.
  const query = buildQuery({ ...debounced, currentBrands: [] });
  const matrix = useApi<Switching>(`/api/switching/${query ? `?${query}` : ""}`);
  const data = matrix.data;

  const cell = (current: string, preferred: string) =>
    data?.cells.find((c) => c.current === current && c.preferred === preferred);
  const values = (data?.cells ?? []).filter((c) => c.value !== null && !c.low_base).map((c) => c.value!);
  const [low, high] = [Math.min(...values), Math.max(...values)];
  const loyalty = [...(data?.loyalty ?? [])].sort((a, b) => (b.value ?? -1) - (a.value ?? -1));
  const name = (slug: string) => data?.brands.find((b) => b.slug === slug)?.name ?? slug;

  return (
    <>
      <FilterBar meta={meta} filters={{ ...filters, currentBrands: [] }} onChange={setFilters} />
      <UnderTheHood metas={[["Switching", data?.meta]]} />
      <div className="grid gap-4 lg:grid-cols-[1fr_16rem]">
        <Panel
          title="Loyalty and switching"
          subtitle="Of the drivers of each brand (rows) shown each brand (columns), the % who prefer it. People can prefer more than one."
          meta={data?.meta}
          loading={matrix.isFetching}
          error={matrix.error}
          table={
            data && {
              columns: ["Drives \\ Prefers", ...data.brands.map((b) => b.name), "Owners"],
              rows: [
                ...data.brands.map((r) => [
                  r.name,
                  ...data.brands.map((c) => cell(r.slug, c.slug)?.value ?? null),
                  data.loyalty.find((l) => l.brand === r.slug)?.owners ?? 0,
                ]),
                ["Everyone", ...data.market.map((m) => m.value), data.meta.n],
              ],
            }
          }
        >
          {data && (
            <>
              <ScrollArea label="Loyalty and switching table" className="overflow-x-auto">
                <table className="w-full border-separate border-spacing-0 text-sm tabular-nums">
                  <thead>
                    <tr>
                      <th scope="col" className="muted sticky left-0 bg-white p-2 text-left text-xs font-medium dark:bg-zinc-900">
                        Drives ↓ · prefers →
                      </th>
                      {data.brands.map((b) => (
                        <th key={b.slug} scope="col" className="muted min-w-[4rem] p-2 text-right text-xs font-medium">{b.name}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.brands.map((r) => (
                      <tr key={r.slug}>
                        <th scope="row" className="sticky left-0 whitespace-nowrap bg-white p-2 text-left font-medium dark:bg-zinc-900">
                          <a {...linkProps(`/brands/${r.slug}`)} className="hover:underline">{r.name}</a>
                        </th>
                        {data.brands.map((c) => (
                          <MatrixCell key={c.slug} cell={cell(r.slug, c.slug)} own={r.slug === c.slug} low={low} high={high} />
                        ))}
                      </tr>
                    ))}
                    <tr>
                      <th scope="row" className="sticky left-0 bg-white p-2 text-left font-semibold dark:bg-zinc-900">Everyone</th>
                      {data.market.map((m) => (
                        <td key={m.brand} className="p-2 text-right font-semibold" title={`n=${m.n.toLocaleString()}`}>
                          {m.value ?? "–"}
                          {m.value !== null && "%"}
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </ScrollArea>
              <p className="muted mt-2 text-xs">
                Ringed cells are loyalty (owners who prefer their own brand).{" "}
                <span className="text-emerald-700 dark:text-emerald-400">▲</span> /{" "}
                <span className="text-orange-700 dark:text-orange-400">▼</span>: these owners prefer that brand significantly
                more or less than the drivers of other brands do ({confidence}%). Faded cells rest on fewer than 50 people. A small
                switching summary answers when only months are filtered; profile filters read the raw ratings.
              </p>
            </>
          )}
        </Panel>

        <Panel title="Loyalty ranking" subtitle="Owners who prefer their own brand" loading={matrix.isFetching} error={matrix.error}>
          <ol className="space-y-1.5 text-sm">
            {loyalty.map((row, i) => (
              <li key={row.brand} className="flex items-baseline gap-2 tabular-nums">
                <span className="muted w-5 text-right">{i + 1}.</span>
                <a {...linkProps(`/brands/${row.brand}`)} className="mr-auto hover:underline">{name(row.brand)}</a>
                <span className="font-semibold">{row.value ?? "–"}{row.value !== null && "%"}</span>
                <span className="muted w-16 text-right text-xs">n={row.owners.toLocaleString()}</span>
              </li>
            ))}
          </ol>
        </Panel>
      </div>
    </>
  );
}

function MatrixCell({ cell, own, low, high }: { cell?: SwitchingCell; own: boolean; low: number; high: number }) {
  if (!cell || cell.value === null) return <td className="muted p-2 text-right">–</td>;
  const share = high > low ? (cell.value - low) / (high - low) : 0.5;
  const background = cell.low_base ? undefined : `rgba(79, 70, 229, ${(0.06 + share * 0.34).toFixed(2)})`;
  return (
    <td
      className={`p-2 text-right ${cell.low_base ? "muted italic" : ""} ${own ? "font-semibold ring-2 ring-inset ring-indigo-600 dark:ring-indigo-400" : ""}`}
      style={{ background }}
      title={`n=${cell.n.toLocaleString()}${cell.low_base ? " (low base)" : ""}`}
    >
      {cell.value}%
      <SignificantMark sig={cell.sig} />
      {cell.low_base && <span className="sr-only"> (low base)</span>}
    </td>
  );
}
