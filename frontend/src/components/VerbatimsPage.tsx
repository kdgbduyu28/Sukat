import { useEffect, useState } from "react";
import { buildQuery } from "../filters";
import { useApi, useDebounced, useLabels, useUrlFilters } from "../hooks";
import { useLocation, useSetParams } from "../router";
import type { Meta, Verbatims } from "../types";
import { FilterBar } from "./FilterBar";
import { Panel } from "./Panel";
import { Quote, searchTerms } from "./Quote";
import { UnderTheHood } from "./UnderTheHood";

const SENTIMENTS = [
  { value: "", label: "Everyone" },
  { value: "promoter", label: "Promoters (9–10)" },
  { value: "passive", label: "Passives (7–8)" },
  { value: "detractor", label: "Detractors (0–6)" },
];
const PAGE = 20;

/**
 * What people wrote: "What's the main reason for your score?"
 * Themes on the left (share of comments, and the NPS of whoever wrote
 * them), the comments on the right, searchable with Postgres full-text search.
 * URL: q= theme= sentiment= plus the usual filters.
 */
export function VerbatimsPage({ meta }: { meta: Meta }) {
  const { params } = useLocation();
  const setParams = useSetParams();
  const [filters, setFilters] = useUrlFilters(meta);
  const { label } = useLabels(meta);
  const [text, setText] = useState(params.get("q") ?? "");
  const q = useDebounced(text, 350);
  const theme = params.get("theme") ?? "";
  const sentiment = SENTIMENTS.some((s) => s.value === params.get("sentiment")) ? params.get("sentiment")! : "";
  const [offset, setOffset] = useState(0);

  useEffect(() => setParams({ q: q.trim() || undefined }), [q, setParams]);
  useEffect(() => setOffset(0), [q, theme, sentiment, filters]);

  const query = buildQuery(useDebounced({ ...filters, weighted: undefined, rolling: undefined }), {
    q: q.trim() || undefined,
    theme: theme || undefined,
    sentiment: sentiment || undefined,
    limit: String(PAGE),
    offset: offset ? String(offset) : undefined,
  });
  const result = useApi<Verbatims>(`/api/verbatims/?${query}`);
  const data = result.data;
  const terms = searchTerms(q);
  const shown = theme ? data?.matching ?? 0 : data?.total ?? 0;

  return (
    <>
      <FilterBar meta={meta} filters={filters} onChange={setFilters} showWeighting={false} />
      <UnderTheHood metas={[["Comments", data?.meta]]} />
      <div className="grid gap-4 lg:grid-cols-[18rem_1fr]">
        <Panel
          title="Themes"
          subtitle="Share of comments, and the NPS of the people who wrote them. Click to read one."
          loading={result.isFetching}
          error={result.error}
          table={data && { columns: ["Theme", "Comments", "%", "NPS"], rows: data.themes.map((t) => [t.label, t.n, t.pct, t.nps]) }}
        >
          <ul className="space-y-1">
            {(data?.themes ?? []).map((t) => (
              <li key={t.theme}>
                <button
                  type="button"
                  aria-pressed={t.theme === theme}
                  onClick={() => setParams({ theme: t.theme === theme ? undefined : t.theme })}
                  className={`w-full rounded-lg px-2 py-1.5 text-left text-sm ${
                    t.theme === theme ? "bg-indigo-50 ring-1 ring-indigo-600 dark:bg-indigo-500/10 dark:ring-indigo-400" : "hover:bg-slate-100 dark:hover:bg-zinc-800"
                  }`}
                >
                  <span className="flex items-baseline gap-2">
                    <span className="mr-auto">{t.label}</span>
                    <span className="tabular-nums">{t.pct}%</span>
                    <span className={`w-10 text-right text-xs tabular-nums ${themeTone(t.nps)}`}>
                      <span className="sr-only">NPS </span>
                      {t.nps === null ? "–" : t.nps > 0 ? `+${t.nps}` : t.nps}
                    </span>
                  </span>
                  <span className="mt-1 block h-1 overflow-hidden rounded bg-slate-200 dark:bg-zinc-800" aria-hidden>
                    <span className="block h-full bg-indigo-600 dark:bg-indigo-400" style={{ width: `${t.pct}%` }} />
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <p className="muted mt-2 text-xs">Right-hand numbers: NPS of the people who mentioned it.</p>
        </Panel>

        <Panel
          title="What people say"
          subtitle="“What's the main reason for your score?” About a quarter of respondents answer."
          meta={data?.meta}
          loading={result.isFetching}
          error={result.error}
        >
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <input
              type="search"
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder='Search, e.g. charging -winter or "sat nav"'
              aria-label="Search comments"
              maxLength={100}
              className="select min-w-0 flex-1"
            />
            <div className="flex flex-wrap gap-1">
              {SENTIMENTS.map((s) => (
                <button
                  key={s.value}
                  type="button"
                  aria-pressed={s.value === sentiment}
                  onClick={() => setParams({ sentiment: s.value || undefined })}
                  className={`chip ${s.value === sentiment ? "chip-on" : "chip-off"}`}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>
          <p role="status" className="muted mb-3 text-xs">
            {data && (
              <>
                {shown.toLocaleString()} comment{shown === 1 ? "" : "s"}
                {theme && ` about ${data.themes.find((t) => t.theme === theme)?.label.toLowerCase() ?? theme}`}
                {q.trim() && ", best matches first"}
                {shown > PAGE && ` · showing ${offset + 1}–${Math.min(offset + PAGE, shown)}`}
              </>
            )}
          </p>
          {data && data.items.length === 0 && <p className="muted text-sm">No comments match.</p>}
          <div className="space-y-4">
            {(data?.items ?? []).map((item) => (
              <Quote key={item.id} item={item} terms={terms} label={label} />
            ))}
          </div>
          {shown > PAGE && (
            <div className="mt-4 flex gap-2">
              <button type="button" className="chip chip-off" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
                ← Previous
              </button>
              <button
                type="button"
                className="chip chip-off"
                disabled={offset + PAGE >= Math.min(shown, 1000)}
                onClick={() => setOffset(offset + PAGE)}
              >
                Next →
              </button>
            </div>
          )}
        </Panel>
      </div>
    </>
  );
}

/** Green for a theme mentioned by happy owners, orange by unhappy ones. */
function themeTone(nps: number | null): string {
  if (nps === null) return "text-slate-600 dark:text-zinc-400";
  if (nps >= 30) return "text-emerald-700 dark:text-emerald-400";
  if (nps < 0) return "text-orange-700 dark:text-orange-400";
  return "text-slate-600 dark:text-zinc-400";
}
