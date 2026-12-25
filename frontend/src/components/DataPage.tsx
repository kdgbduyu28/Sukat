import { useApi } from "../hooks";
import type { Meta, Option, WaveBase } from "../types";
import { Panel } from "./Panel";
import { SampleBalancePanel } from "./SampleBalancePanel";
import { SampleSizePanel } from "./SampleSizePanel";
import { ScrollArea } from "./ScrollArea";

const QUESTIONS: { field: string; question: string; answers: string; meta?: keyof Meta }[] = [
  { field: "age_band", question: "Which age group are you in?", answers: "One band", meta: "age_bands" },
  { field: "gender", question: "Which best describes you?", answers: "One option", meta: "genders" },
  { field: "region", question: "Where in the UK do you live?", answers: "One of 12 regions", meta: "regions" },
  { field: "fuel_type", question: "What does your main car run on?", answers: "One fuel type", meta: "fuel_types" },
  { field: "current_brand", question: "Which brand is your main car?", answers: "One brand", meta: "brands" },
  { field: "intent", question: "When do you expect to buy your next car?", answers: "0-6m, 6-12m, 12m+, none" },
  { field: "nps", question: "How likely are you to recommend your car's brand? (0–10)", answers: "9–10 promoter, 7–8 passive, 0–6 detractor" },
  { field: "satisfaction", question: "How satisfied are you with your car? (1–5)", answers: "1 very dissatisfied … 5 very satisfied" },
  { field: "<brand>", question: "For each brand shown: heard of it? would consider it? prefer it?", answers: "Each level includes the ones before" },
];

/** The data dictionary: what was asked, the codes, and each month's sample. */
export function DataPage({ meta }: { meta: Meta }) {
  const waves = useApi<{ data: WaveBase[] }>("/api/waves/");
  const rows = waves.data?.data ?? [];
  const total = rows.reduce((sum, r) => sum + r.n, 0);

  const codes = (key?: keyof Meta) => {
    if (!key) return null;
    if (key === "brands") return meta.brands.map((b) => b.slug).join(", ");
    return (meta[key] as Option[]).map((o) => o.value).join(", ");
  };

  return (
    <div className="grid gap-4">
      <Panel
        title="Questions"
        subtitle="What each respondent answers, and the codes the API, filters and CSV import use"
        table={{
          columns: ["Field", "Question", "Answers", "Codes"],
          rows: QUESTIONS.map((q) => [q.field, q.question, q.answers, codes(q.meta) ?? ""]),
        }}
      >
        <ScrollArea label="Questions and codes" className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="muted text-xs">
              <tr>
                <th scope="col" className="p-2 font-medium">Field</th>
                <th scope="col" className="p-2 font-medium">Question</th>
                <th scope="col" className="p-2 font-medium">Answers and codes</th>
              </tr>
            </thead>
            <tbody>
              {QUESTIONS.map((q) => (
                <tr key={q.field} className="border-t border-slate-200 align-top dark:border-zinc-800">
                  <td className="p-2 font-mono text-xs">{q.field}</td>
                  <td className="p-2">{q.question}</td>
                  <td className="p-2">
                    {q.answers}
                    {q.meta && <span className="muted block font-mono text-xs">{codes(q.meta)}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
      </Panel>

      <SampleBalancePanel meta={meta} />

      <div id="sample-size" className="scroll-mt-4">
        <SampleSizePanel />
      </div>

      <Panel
        title="Survey months"
        subtitle={`${rows.length} months, ${total.toLocaleString()} respondents. Weighting efficiency is the effective base as a share of the real one: how much weighting cost.`}
        loading={waves.isFetching}
        error={waves.error}
        table={{
          columns: ["Month", "Respondents", "Brand ratings", "Effective base", "Weighting efficiency %"],
          rows: rows.map((r) => [r.wave, r.n, r.ratings, r.effective_base, r.efficiency_pct]),
        }}
      >
        <ScrollArea label="Sample by month" className="max-h-[28rem] overflow-auto">
          <table className="w-full text-right text-sm tabular-nums">
            <thead className="muted sticky top-0 bg-white text-xs dark:bg-zinc-900">
              <tr>
                <th scope="col" className="p-2 text-left font-medium">Month</th>
                <th scope="col" className="p-2 font-medium">Respondents</th>
                <th scope="col" className="p-2 font-medium">Brand ratings</th>
                <th scope="col" className="p-2 font-medium">Effective base</th>
                <th scope="col" className="p-2 font-medium">Weighting efficiency</th>
              </tr>
            </thead>
            <tbody>
              {[...rows].reverse().map((r) => (
                <tr key={r.wave} className="border-t border-slate-200 dark:border-zinc-800">
                  <td className="p-2 text-left">{r.wave}</td>
                  <td className="p-2">{r.n.toLocaleString()}</td>
                  <td className="p-2">{r.ratings.toLocaleString()}</td>
                  <td className="p-2">{r.effective_base.toLocaleString()}</td>
                  <td className="p-2">
                    <span className="inline-flex items-center gap-2">
                      <span className="h-1.5 w-16 overflow-hidden rounded bg-slate-200 dark:bg-zinc-800" aria-hidden>
                        <span className="block h-full bg-indigo-600 dark:bg-indigo-400" style={{ width: `${r.efficiency_pct}%` }} />
                      </span>
                      {r.efficiency_pct}%
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
      </Panel>
    </div>
  );
}
