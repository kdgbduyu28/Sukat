import { buildQuery } from "../filters";
import { useApi, useDebounced, useUrlFilters } from "../hooks";
import { linkProps } from "../router";
import type { Insight, Insights, Meta } from "../types";
import { FilterBar } from "./FilterBar";
import { Panel } from "./Panel";
import { UnderTheHood } from "./UnderTheHood";

const SECTIONS: { kind: Insight["kind"]; title: string; subtitle: string }[] = [
  { kind: "change", title: "This month", subtitle: "Significant moves since the month before" },
  { kind: "trend", title: "Over the period", subtitle: "First three months of the range against the last three" },
  { kind: "segment", title: "Where each brand is strongest", subtitle: "The group that considers it most, against everyone else" },
];

/**
 * The findings a researcher would point out first, written as sentences.
 * Every one passed a 95% significance test with at least 50 people a side,
 * so an empty section means "nothing real changed", not "no data".
 */
export function InsightsPage({ meta }: { meta: Meta }) {
  const [filters, setFilters] = useUrlFilters(meta);
  const debounced = useDebounced(filters);
  const query = buildQuery({ ...debounced, rolling: undefined });
  const result = useApi<Insights>(`/api/insights/${query ? `?${query}` : ""}`);
  const data = result.data;
  const items = data?.items ?? [];

  return (
    <>
      <FilterBar meta={meta} filters={filters} onChange={setFilters} />
      <UnderTheHood metas={[["Insights", data?.meta]]} />
      <div className="grid gap-4 lg:grid-cols-3">
        {SECTIONS.map((section) => {
          const found = items.filter((item) => item.kind === section.kind);
          return (
            <Panel
              key={section.kind}
              title={section.title}
              subtitle={section.kind === "change" && data?.latest ? `${section.subtitle} (${data.latest})` : section.subtitle}
              meta={section.kind === "change" ? data?.meta : undefined}
              loading={result.isFetching}
              error={result.error}
              table={{
                columns: ["Brand", "Finding", "Size (pts)"],
                rows: found.map((item) => [item.name, item.text, item.size]),
              }}
            >
              {data && found.length === 0 && (
                <p className="muted text-sm">Nothing significant under these filters.</p>
              )}
              <ul className="space-y-3 text-sm">
                {found.map((item) => (
                  <li key={`${item.brand}-${item.metric ?? item.dimension}`} className="flex gap-2">
                    <Arrow item={item} />
                    <span>
                      {item.text}{" "}
                      <a {...linkProps(brandLink(item, query))} className="link-inline whitespace-nowrap text-xs">
                        See {item.name} →
                      </a>
                    </span>
                  </li>
                ))}
              </ul>
            </Panel>
          );
        })}
      </div>
    </>
  );
}

function Arrow({ item }: { item: Insight }) {
  if (item.kind === "segment") return <span className="text-indigo-600 dark:text-indigo-400" aria-hidden>●</span>;
  return item.direction === "up" ? (
    <span className="text-emerald-700 dark:text-emerald-400" role="img" aria-label="up">▲</span>
  ) : (
    <span className="text-orange-700 dark:text-orange-400" role="img" aria-label="down">▼</span>
  );
}

/** The brand page that shows this finding: a segment finding opens on that question. */
function brandLink(item: Insight, query: string): string {
  const params = new URLSearchParams(query);
  if (item.dimension) params.set("by", item.dimension);
  const search = params.toString();
  return `/brands/${item.brand}${search ? `?${search}` : ""}`;
}
