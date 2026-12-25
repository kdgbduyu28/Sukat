import { useEffect, useState } from "react";
import { apiDownload } from "../api";
import { useAuth } from "../auth";
import { useApi, type LabelFn } from "../hooks";
import type { CursorPage, RespondentRow } from "../types";
import { ScrollArea } from "./ScrollArea";

/** API paths only: DRF's "next" links are absolute, but API_BASE is added by apiGet. */
function toPath(url: string): string {
  const parsed = new URL(url, window.location.origin);
  return parsed.pathname + parsed.search;
}

/** Raw respondents behind the filters, 25 at a time (cursor pagination), with CSV export. */
export function RespondentsTable({ query, label }: { query: string; label: LabelFn }) {
  const { token } = useAuth();
  const firstPage = `/api/respondents/${query ? `?${query}` : ""}`;
  const [page, setPage] = useState(firstPage);
  useEffect(() => setPage(firstPage), [firstPage]); // new filters → back to page one
  const [exporting, setExporting] = useState<string | null>(null);

  const { data, isFetching, error } = useApi<CursorPage<RespondentRow>>(page);
  const go = (url: string | null) => url && setPage(toPath(url));

  async function exportCsv() {
    setExporting("Preparing…");
    try {
      const { truncated } = await apiDownload(
        `/api/respondents/export/${query ? `?${query}` : ""}`,
        token!,
        "sukat-respondents.csv",
      );
      setExporting(truncated ? "Saved the newest 10,000 rows." : "Saved.");
    } catch {
      setExporting("Export failed. Try again.");
    }
  }

  const button = "rounded border border-slate-300 px-2 py-1 text-xs disabled:opacity-40 dark:border-zinc-700";
  return (
    <section className="card" aria-labelledby="respondents-heading">
      <header className="mb-3 flex flex-wrap items-center gap-2">
        <h2 id="respondents-heading" className="mr-auto font-semibold">Respondents</h2>
        <span role="status" className="muted text-xs">{exporting ?? (isFetching ? "Loading…" : "")}</span>
        <button type="button" onClick={exportCsv} className={button} title="Up to 10,000 rows">
          Export CSV
        </button>
        <button type="button" disabled={!data?.previous} onClick={() => go(data?.previous ?? null)} className={button}>
          ← Newer
        </button>
        <button type="button" disabled={!data?.next} onClick={() => go(data?.next ?? null)} className={button}>
          Older →
        </button>
      </header>
      {error ? (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">Couldn't load respondents.</p>
      ) : (
        <ScrollArea label="Respondents table" className="overflow-x-auto">
          <table className="w-full whitespace-nowrap text-left text-sm">
            <thead className="muted text-xs uppercase">
              <tr>
                {["ID", "Wave", "Age", "Gender", "Region", "Fuel", "Drives", "NPS", "Satisfaction"].map((h) => (
                  <th key={h} scope="col" className="py-1 pr-3 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data?.results.map((r) => (
                <tr key={r.id} className="border-t border-slate-100 tabular-nums dark:border-zinc-800">
                  <td className="muted py-1 pr-3">{r.id}</td>
                  <td className="py-1 pr-3">{r.wave}</td>
                  <td className="py-1 pr-3">{label("age_bands", r.age_band)}</td>
                  <td className="py-1 pr-3">{label("genders", r.gender)}</td>
                  <td className="py-1 pr-3">{label("regions", r.region)}</td>
                  <td className="py-1 pr-3">{label("fuel_types", r.fuel_type)}</td>
                  <td className="py-1 pr-3">{label("brands", r.current_brand)}</td>
                  <td className="py-1 pr-3">{r.nps}</td>
                  <td className="py-1 pr-3">{r.satisfaction}</td>
                </tr>
              ))}
              {data && data.results.length === 0 && (
                <tr><td colSpan={9} className="muted py-4 text-center">Nobody matches these filters.</td></tr>
              )}
            </tbody>
          </table>
        </ScrollArea>
      )}
    </section>
  );
}
