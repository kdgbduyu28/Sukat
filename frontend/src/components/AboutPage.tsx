import type { ReactNode } from "react";
import { API_BASE } from "../api";
import { useDocumentTitle } from "../pages";
import { linkProps } from "../router";

const REPO = "https://github.com/kdgbduyu28/Sukat";

/** How Sukat works, for visitors: public, no sign-in needed. */
export function AboutPage() {
  useDocumentTitle("How it works");
  return (
    <main className="mx-auto max-w-3xl space-y-6 p-4 sm:p-8">
      <header className="flex items-center gap-3">
        <a {...linkProps("/")} className="mr-auto flex items-center gap-2">
          <img src="/favicon.svg" alt="" className="h-8 w-8" />
          <span className="text-lg font-semibold">Sukat</span>
        </a>
        <a {...linkProps("/")} className="rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700">
          Open the dashboard
        </a>
      </header>

      <div>
        <h1 className="text-3xl font-semibold">How it works</h1>
        <p className="muted mt-2">
          Sukat (Filipino for "measure") turns survey answers into dashboards: which car brands people know, would
          consider and prefer, how loyal owners are, and how that differs by age, region or the car they drive. It's
          built to show the parts that make that hard: speed on big tables, and honesty about small samples and noise.
        </p>
      </div>

      <Section title="The data">
        <p>
          Every respondent and every brand is <b>generated</b>; nothing is real. The made-up survey runs monthly for two
          years. Each person gives their age band, gender, region, fuel type and current car, scores it 0–10 (NPS) and
          1–5 (satisfaction), and rates ten brands: aware, would consider, prefer.
        </p>
        <p>
          It has stories to find: electric ownership grows from 5% to 25%; one brand's consideration halves from one
          month; brands appeal to different people (one to EV drivers and the young, another to Scotland and older
          buyers). The live demo has 100,000 respondents; the full local dataset has 1 million and 10 million ratings.
        </p>
      </Section>

      <Section title="Base sizes">
        <p>
          Every number carries <b>n</b>, the people it rests on. Below 50, results are flagged as indicative only: a few
          people more or less would move them a lot.
        </p>
      </Section>

      <Section title="Real changes, not noise">
        <p>
          Each month asks different people, so numbers wobble even when nothing changed. A change between months, a gap
          between two groups, or a crosstab cell against the rest of the table is marked only when it passes a
          two-sided <b>z test at 95%</b> with at least 50 people on each side: a two-proportion test for percentages, and
          for NPS a test using its variance, (p + d) − (p − d)², where p and d are the promoter and detractor shares.
        </p>
        <p>
          The <b>Confidence</b> menu changes the level to 90% (more marks, more false alarms) or 99% (fewer), and margins
          of error follow it.
        </p>
      </Section>

      <Section title="Margins of error and insights">
        <p>
          Each trend point carries its <b>95% margin of error</b>, shaded on the brand charts: on 1,000 people a 50%
          result is really 47–53%. Weighted results use the effective base, so their margins are wider, as they should
          be.
        </p>
        <p>
          The <b>Insights</b> page writes the findings out as sentences: this month's significant moves, the first
          three months against the last three, and the group where each brand is strongest. Each passed the same 95%
          test, so an empty list means nothing real changed.
        </p>
      </Section>

      <Section title="Weighting">
        <p>
          Like most online panels, the sample has too many young people. With <b>Weighted to UK</b> on, each respondent
          counts more or less than one person so that each month matches the UK by age, gender and region, using rim
          weighting ("raking"): match ages, then genders, then regions, and repeat until all three fit. Extreme weights
          are capped at 0.2–5.
        </p>
        <p>
          Uneven weights make results noisier, so significance tests then use the <b>effective base</b>, (Σw)² / Σw²,
          which is smaller than the head count. The low-base warning still counts real people.
        </p>
        <p>
          The <b>3-month average</b> switch pools each point with the two months before it. A change is then tested
          against the three months before that, never an overlapping window, because overlapping windows share people
          and the test needs two independent samples.
        </p>
      </Section>

      <Section title="Loyalty and switching">
        <p>
          The <b>Switching</b> page crosses the brand people drive with the brand they'd choose next. The diagonal is
          loyalty; off it, a cell is marked when one brand's owners lean towards a rival significantly more than the
          rest of the market does, which is where that brand is most likely to lose them. A small summary of month ×
          brand driven × brand rated answers it in milliseconds; with age or region filters it reads the raw ratings.
        </p>
      </Section>

      <Section title="What people say">
        <p>
          A quarter of respondents explain their score in words. Each answer is <b>coded</b> into a theme (price,
          reliability, range and charging…) by keyword rules, the same rules for generated and imported comments, so
          themes can be counted and compared by the NPS of the people who raised them.
        </p>
        <p>
          Search uses <b>Postgres full-text search</b>: English stemming ("charged" finds "charging"), web syntax
          (<code>charging -winter</code>, <code>"sat nav"</code>), ranked results, and a GIN index so it doesn't read
          every comment.
        </p>
      </Section>

      <Section title="Speed">
        <p>
          Dashboards read <b>summary tables</b>: counts and weighted sums per month × brand × age × gender × region ×
          fuel, rebuilt with one <code>INSERT … SELECT … GROUP BY</code> after each data load. Their size depends on the
          number of combinations, not on respondents. On 10 million ratings the brand funnel takes 44 ms instead of
          707 ms. The API falls back to the raw tables only when a summary can't answer, and says so: watch the{" "}
          <b>Under the hood</b> strip, or tick "Force raw tables" to compare.
        </p>
        <p>
          Answers are <b>cached</b> under a data version that every rebuild bumps, so repeated questions skip the
          database and new data is never served stale.
        </p>
      </Section>

      <Section title="New data">
        <p>
          A new month arrives as a CSV uploaded in the Django admin. The whole file is checked first and nothing loads
          unless every row is valid. Then it's bulk-loaded with Postgres <code>COPY</code>, weighted, summarised, and a
          signal tells listeners about it: today, alerts for people watching a brand that moved.
        </p>
      </Section>

      <Section title="Built with">
        <p>
          Python, Django 5 and Django REST Framework on PostgreSQL; React, TypeScript, Tailwind, TanStack Query and
          Recharts; pytest, Vitest and GitHub Actions; hosted for free on Render, Neon and Cloudflare Pages.
        </p>
        <p className="flex flex-wrap gap-4">
          <a href={REPO} className="link" target="_blank" rel="noreferrer">Source on GitHub ↗</a>
          <a href={`${API_BASE}/api/docs/`} className="link" target="_blank" rel="noreferrer">API docs ↗</a>
        </p>
      </Section>
    </main>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="card space-y-3 text-sm leading-relaxed">
      <h2 className="text-base font-semibold">{title}</h2>
      {children}
    </section>
  );
}
