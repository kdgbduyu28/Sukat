import { useId, useState, type ReactNode } from "react";
import { downloadCsv, slugify } from "../csv";
import type { EnvelopeMeta } from "../types";
import { linkProps } from "../router";
import { LowBaseBadge } from "./LowBaseBadge";
import { ScrollArea } from "./ScrollArea";

export interface TableView {
  columns: string[];
  rows: (string | number | null)[][];
  /** Where each row's first cell links to, if anywhere (the CSV leaves these out). */
  links?: string[];
}

interface Props {
  title: string;
  subtitle?: string;
  meta?: EnvelopeMeta;
  loading?: boolean;
  error?: unknown;
  controls?: ReactNode;
  table?: TableView;
  className?: string;
  children: ReactNode;
}

/** A dashboard card: title, base size warning, chart or table, CSV export and errors. */
export function Panel({ title, subtitle, meta, loading, error, controls, table, className = "", children }: Props) {
  const [showTable, setShowTable] = useState(false);
  const headingId = useId();
  return (
    <section
      className={`card flex min-w-0 flex-col print:break-inside-avoid print:shadow-none ${className}`}
      aria-labelledby={headingId}
      aria-busy={loading || undefined}
    >
      <header className="mb-3 flex flex-wrap items-start gap-2">
        <div className="mr-auto min-w-0">
          <h2 id={headingId} className="font-semibold">{title}</h2>
          {subtitle && <p className="muted text-xs">{subtitle}</p>}
        </div>
        {meta && <LowBaseBadge n={meta.n} />}
        <span className="muted text-xs" role="status" aria-live="polite">
          {loading ? "Updating…" : ""}
        </span>
        {table && (
          <span className="flex gap-2 print:hidden">
            <button
              type="button"
              onClick={() => setShowTable((v) => !v)}
              className="link text-xs"
              aria-label={showTable ? `Show ${title} as a chart` : `Show ${title} as a table`}
            >
              {showTable ? "Chart" : "Table"}
            </button>
            <button
              type="button"
              onClick={() => downloadCsv(`sukat-${slugify(title)}.csv`, [table.columns, ...table.rows])}
              className="link text-xs"
              title="Download this panel's numbers as CSV"
              aria-label={`Download ${title} as CSV`}
            >
              CSV
            </button>
          </span>
        )}
      </header>
      {controls && <div className="mb-3 flex flex-wrap gap-2 print:hidden">{controls}</div>}
      {error ? (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">Couldn't load this panel. {describeError(error)}</p>
      ) : showTable && table ? (
        <ScrollArea label={`${title} table`} className="max-h-80 overflow-auto">
          <table className="w-full text-left text-sm">
            <thead className="muted sticky top-0 bg-white text-xs uppercase dark:bg-zinc-900">
              <tr>{table.columns.map((c, i) => <th key={i} scope="col" className="py-1 pr-3 font-medium">{c}</th>)}</tr>
            </thead>
            <tbody>
              {table.rows.map((row, i) => (
                <tr key={i} className="border-t border-slate-100 dark:border-zinc-800">
                  {row.map((cell, j) => (
                    <td key={j} className="py-1 pr-3 tabular-nums">
                      {j === 0 && table.links?.[i] ? <a {...linkProps(table.links[i])} className="link">{cell}</a> : cell ?? "–"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
      ) : (
        children
      )}
    </section>
  );
}

function describeError(error: unknown): string {
  if (error && typeof error === "object" && "body" in error && error.body) {
    return JSON.stringify(error.body);
  }
  return error instanceof Error ? error.message : "";
}
