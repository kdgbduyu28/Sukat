import { useChartTheme } from "../chartTheme";
import type { Envelope, OwnerRow } from "../types";
import { Panel } from "./Panel";

/** How a brand's drivers feel about it, against everyone matching the filters. */
export function OwnersPanel({ owners, name, loading, error }: { owners?: Envelope<OwnerRow>; name: string; loading: boolean; error?: unknown }) {
  const theme = useChartTheme();
  const rows = owners?.data ?? [];
  const label = (row: OwnerRow) => (row.group === "drivers" ? `${name} drivers` : "Everyone");

  return (
    <Panel
      title="Owners"
      subtitle={`How ${name} drivers rate their car, against everyone matching the filters`}
      meta={owners?.meta}
      loading={loading}
      error={error}
      table={
        owners && {
          columns: ["Group", "n", "NPS", "Promoters %", "Passives %", "Detractors %", "Satisfaction (1–5)", "In the market %"],
          rows: rows.map((r) => [label(r), r.n, r.nps, r.promoters_pct, r.passives_pct, r.detractors_pct, r.satisfaction, r.in_market_pct]),
        }
      }
    >
      <div className="space-y-4">
        {rows.map((row) => (
          <div key={row.group}>
            <div className="mb-1 flex items-baseline gap-2 text-sm">
              <span className="font-medium">{label(row)}</span>
              <span className="muted text-xs">n={row.n.toLocaleString()}</span>
              <span className="ml-auto tabular-nums">NPS {row.nps ?? "–"}</span>
            </div>
            {/* Promoters, passives and detractors as one 100% bar. */}
            <div className="flex h-3 overflow-hidden rounded-full" role="img" aria-label={`${row.promoters_pct}% promoters, ${row.passives_pct}% passives, ${row.detractors_pct}% detractors`}>
              <span style={{ width: `${row.promoters_pct}%`, background: theme.up }} />
              <span style={{ width: `${row.passives_pct}%`, background: theme.lowBase }} />
              <span style={{ width: `${row.detractors_pct}%`, background: theme.down }} />
            </div>
            <div className="muted mt-1 flex gap-4 text-xs tabular-nums">
              <span>{row.promoters_pct}% promoters</span>
              <span>{row.passives_pct}% passives</span>
              <span>{row.detractors_pct}% detractors</span>
            </div>
          </div>
        ))}
        {rows.length === 2 && (
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <Compare
              term="Satisfaction"
              note="mean, 1 to 5"
              drivers={rows[0].satisfaction}
              market={rows[1].satisfaction}
            />
            <Compare
              term="In the market"
              note="buying within 6 months"
              drivers={rows[0].in_market_pct}
              market={rows[1].in_market_pct}
              unit="%"
            />
          </dl>
        )}
      </div>
    </Panel>
  );
}

function Compare(props: { term: string; note: string; drivers: number | null; market: number | null; unit?: string }) {
  const { term, note, drivers, market, unit = "" } = props;
  return (
    <div className="rounded-lg bg-slate-50 p-3 dark:bg-zinc-800/60">
      <dt className="muted text-xs">{term} · {note}</dt>
      <dd className="mt-1 text-lg font-semibold tabular-nums">
        {drivers ?? "–"}{drivers !== null && unit}
        <span className="muted ml-2 text-xs font-normal">vs {market ?? "–"}{market !== null && unit} everyone</span>
      </dd>
    </div>
  );
}
