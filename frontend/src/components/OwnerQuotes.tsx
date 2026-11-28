import { buildQuery } from "../filters";
import { useApi, useLabels } from "../hooks";
import { linkProps } from "../router";
import type { Filters, Meta, Verbatims } from "../types";
import { Panel } from "./Panel";
import { Quote } from "./Quote";

/** Three things happy owners say about a brand, and three things unhappy ones say. */
export function OwnerQuotes({ meta, slug, name, filters }: { meta: Meta; slug: string; name: string; filters: Filters }) {
  const { label } = useLabels(meta);
  const base = { ...filters, currentBrands: [slug], weighted: undefined, rolling: undefined };
  const fetch = (sentiment: string) => `/api/verbatims/?${buildQuery(base, { sentiment, limit: "3" })}`;
  const promoters = useApi<Verbatims>(fetch("promoter"));
  const detractors = useApi<Verbatims>(fetch("detractor"));
  const more = `/comments?${buildQuery(base)}`;

  const column = (title: string, result: typeof promoters, tone: string) => (
    <div className="min-w-0 space-y-3">
      <h3 className={`text-xs font-semibold uppercase tracking-wide ${tone}`}>{title}</h3>
      {result.data?.items.length === 0 && <p className="muted text-sm">No comments under these filters.</p>}
      {result.data?.items.map((item) => <Quote key={item.id} item={item} label={label} />)}
    </div>
  );

  return (
    <Panel
      className="lg:col-span-2"
      title="What owners say"
      subtitle={`${name} drivers on the main reason for their score`}
      meta={promoters.data && detractors.data ? { ...promoters.data.meta, n: promoters.data.total + detractors.data.total } : undefined}
      loading={promoters.isFetching || detractors.isFetching}
      error={promoters.error ?? detractors.error}
    >
      <div className="grid gap-6 md:grid-cols-2">
        {column("Promoters (9–10)", promoters, "text-emerald-700 dark:text-emerald-400")}
        {column("Detractors (0–6)", detractors, "text-orange-700 dark:text-orange-400")}
      </div>
      <a {...linkProps(more)} className="link mt-3 inline-block text-xs print:hidden">
        Read and search every comment from {name} drivers →
      </a>
    </Panel>
  );
}
