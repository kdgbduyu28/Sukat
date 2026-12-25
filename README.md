# Sukat

**Survey insights for UK car buyers: a Django REST Framework API over Postgres,
with a React + TypeScript dashboard.**

**Live demo: https://sukat-insights.pages.dev** (one click, no sign-up) ·
**API docs: https://sukat-api-muad.onrender.com/api/docs/**

<p align="center">
  <img src="docs/screenshot.png" alt="Sukat on a desktop browser" width="72%">
  <img src="docs/screenshot-mobile.png" alt="Sukat on a phone" width="22%">
</p>

Sukat (Filipino for "measure") turns a large table of survey responses into
filterable dashboards: brand funnels, NPS trends, segment comparisons. It shows
which differences are real and which are noise. **All data is generated.**
The brands are invented and no respondent is a real person.

## What it does

- **Dashboard:** NPS by month, awareness → consideration → preference funnels
  and breakdowns by age, gender, region and fuel type. Filter by survey month,
  profile and the brand people drive.
- **Brand pages:** a brand's funnel and NPS over time, who drives it compared
  with the whole market, how its owners feel (NPS split, satisfaction, how
  many are about to buy again), and a list of what changed.
- **Crosstabs:** any metric with one profile question down the side and another
  across (say, consideration of a brand by age and region), each cell shaded
  and tested against the rest of the table, like the banner tables research
  teams live in.
- **Loyalty and switching:** the brand people drive against the brand they'd
  choose next, from a small month × brand × brand summary (milliseconds on
  10M ratings; raw tables only when age or region filters are set). The diagonal is loyalty, and a cell is flagged when a brand's
  owners lean towards a rival more than the rest of the market does.
- **Movers:** brands whose consideration or NPS changed significantly since
  the previous month, at the top of the dashboard.
- **Compare two groups:** for example under-35s against over-55s, or EV
  against petrol drivers. Every brand's consideration and NPS appear side by
  side.
- **Significance flags:** a change or difference is marked only when it passes
  a two-sided z test at 95% with at least 50 people on each side
  (two-proportion test for percentages; a variance-based test for NPS). That's
  how research tools avoid reporting noise. The level can be switched to 90%
  or 99%, and margins of error follow it.
- **Base sizes everywhere:** every number carries the count of respondents
  behind it, and results on fewer than 50 are flagged as indicative only.
- **Survey weighting:** a switch weights results to the UK population by
  age, gender and region, using rim weighting (raking) per survey month.
  Significance tests then use the effective base size, (Σw)² / Σw².
- **Shareable and saved views:** the page, filters and panel settings all live
  in the URL. "Save view" keeps one under a name. Each "Try the demo" visitor
  gets their own temporary account, deleted after 24 hours.
- **Watchlist and alerts:** watch a brand and get an in-app alert when it
  moves significantly. The importer sends a Django signal when a month lands,
  and a listener writes the alerts.
- **Audience size:** filters show roughly how many UK motorists the group
  represents, from its weighted share.
- **3-month rolling average:** a switch pools each trend point with the two
  months before it (three times the people, less noise). Changes are then
  tested against the previous non-overlapping window, since overlapping
  windows share respondents.
- **Head to head:** two brands side by side: a scorecard, both trends on one
  chart, who drives each, and how many of each one's owners prefer the other.
  Not significance-tested, on purpose: the same people rate both brands.
- **Rival on the brand chart:** put another brand's NPS line next to this one.
- **Quick jump:** Ctrl/⌘ K (or /) goes to any page, brand or saved view.
- **Market:** who drives what and the fuel mix, month by month, as stacked
  shares with each month's significant moves (the EV rise is plain to see).
- **Comments (verbatims):** a quarter of respondents say why they scored
  their brand. Answers are coded into themes, counted with the NPS of the
  people who wrote them, and searchable with **Postgres full-text search**
  (web syntax, English stemming, ranked, GIN-indexed). Brand pages quote
  three promoters and three detractors.
- **Insights:** the findings a researcher would lead with, written as
  sentences (this month's significant moves, the first three months against
  the last three, and each brand's strongest segment), each linking to its chart.
- **Margins of error:** every trend point carries its 95% margin (from the
  effective base when weighted), shaded on the brand charts.
- **Use the API:** a page with your token and copy-paste `curl` examples.
- **Notes on months:** pin "price rise announced" to a month and it shows as
  a numbered line on that brand's trend charts (or on every brand's).
- **Data dictionary:** every question and code, each month's sample size,
  effective base and weighting efficiency, and the sample against UK targets
  before and after weighting.
- **Print / PDF brand reports** and a public **How it works** page.
- **Monthly data import:** upload a new survey month as CSV in the Django
  admin. The whole file is validated first, then bulk-loaded with `COPY`,
  weighted, and the summaries are rebuilt. Every upload is logged.
- **CSV export:** from any chart, and up to 10,000 respondents streamed from
  the API.
- **Sample size calculator:** people needed to flag a change of a given size,
  the smallest change a sample can flag (at a chosen confidence and power),
  and the extra interviews weighting costs, from the latest weighting efficiency.
- **Accessible:** every chart has a table view and a description in words,
  lines differ by dash as well as colour, keyboard focus is visible and follows
  you to a new page, a skip link jumps past the navigation, loading and errors
  are announced to screen readers, and reduced-motion settings are respected.
- **Phones and dark mode.**

## Built for speed on big tables

Locally the dataset is **1M respondents and 10M brand ratings** across 24
monthly waves; the live demo runs 100k respondents to fit a free database.

Dashboards read **pre-aggregated summary tables** rebuilt after each data load,
and fall back to the raw tables only when a summary can't answer (and say so).
Answers are **cached** under a data version that every summary rebuild bumps,
so repeat questions skip the database and new data is never served stale.
The same key is sent as an **ETag**: a browser that already has an answer
gets `304 Not Modified` with no body until new data lands. Every answer also
carries a `Server-Timing` header (compute time, cache hit or miss), and a
**System** page shows table sizes, the last summary build, imports and the
cache hit rate.
On the 1M dataset the brand funnel takes 44 ms instead of 707 ms, and
consideration by age 7 ms instead of 438 ms. An "Under the hood" strip on the
dashboard shows which tables answered and how long each query took, and a
switch forces the raw tables for comparison.
Measurements and query plans: [docs/performance.md](docs/performance.md).

## Architecture

```
React + TypeScript (Vite)          Django + DRF                    Postgres
Cloudflare Pages                   Render (Gunicorn)               Neon
┌──────────────────────┐  HTTPS   ┌─────────────────────────┐     ┌──────────────────────────┐
│ Dashboard · Brands   │ ───────▶ │ Serializers validate    │     │ survey_respondent        │
│ Compare · CSV        │  token   │   every filter (400s)   │     │ survey_brandrating       │
│ URL = shareable view │ ◀─────── │ metrics.py: raw OR      │ ──▶ │                          │
│ React Query cache    │   JSON   │   summary tables        │     │ respondentsummary        │
└──────────────────────┘          │ stats.py: z tests       │     │ ratingsummary            │
                                  │ Per-IP rate limits      │     └──────────────────────────┘
                                  └─────────────────────────┘        rebuilt after each load
```

- **Backend:** Django 5.2, Django REST Framework, drf-spectacular (OpenAPI +
  Swagger UI), psycopg 3, WhiteNoise, Gunicorn. The data is bulk-loaded with
  Postgres `COPY`, summaries are built with `INSERT … SELECT … GROUP BY`, and
  the respondents list uses cursor pagination.
- **Frontend:** React 19, TypeScript, Vite, Tailwind, TanStack Query,
  Recharts. Routing is a small `pushState` router with all state in the URL.
- **Quality:** 216 backend tests (pytest-django; including tests proving the
  summary and raw tables give identical numbers), 34 frontend tests (Vitest +
  Testing Library), browser and accessibility tests (Playwright + axe), ruff, and
  GitHub Actions CI with a real Postgres service.

## Run it locally

Needs Postgres.app (or Docker), [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
make db-init        # create + start a local Postgres on port 5434
make seed           # 1M respondents (~3 min, ~1.4 GB); or make seed-demo (100k) / seed-small (20k)
                    # try the import: cd backend && uv run python manage.py sample_wave_csv --month 2026-12 > wave.csv
make api            # Django on http://localhost:8000
make web            # dashboard on http://localhost:5173 (another terminal)
```

Click **Try the demo**, or sign in as `demo` / `sukat-demo`. No Postgres.app?
Run `docker compose up -d` instead of `make db-init` (same port and login).

```bash
make test           # backend (pytest) + frontend (vitest)
make lint           # ruff + TypeScript typecheck
make test-e2e       # browser + accessibility tests (Playwright)
make bench          # time each metric on raw vs summary tables
```

### Browser tests

[`frontend/e2e/`](frontend/e2e) drives the built dashboard in Chromium against
the real Django API: signing in, filtering, changing a chart's question,
exporting, comparing, saved views, keyboard use and a phone-sized run. Every
main page is scanned with [axe](https://github.com/dequelabs/axe-core) for
WCAG 2.1 A and AA problems, in light and dark.

`npm run e2e` starts everything itself: it migrates and seeds 12,000 generated
respondents into a database of its own (`sukat_e2e`, emptied on every run),
then starts the API on port 8031 and the dashboard on 5191. The addresses are
fixed to this machine, and a request to any other host fails the test, so a
run can't reach the live site or its data. `make test-e2e` creates the
database first; the browser needs one `npx playwright install chromium` (in
`frontend/`). CI runs the same tests on every push and keeps the report and
traces of a failed run for a week.

## Deploy (all free tiers, no card)

1. **Neon:** create a project and copy its connection string. Load the demo
   data from your machine:
   `cd backend && DATABASE_URL='postgres://…' uv run python manage.py migrate && DATABASE_URL='postgres://…' uv run python manage.py seed_survey --respondents 100000`
2. **Render:** New → Blueprint → this repo ([render.yaml](render.yaml)).
   Paste the Neon string as `DATABASE_URL`.
3. **Cloudflare Pages:**
   `SUKAT_API_URL=https://sukat-api-muad.onrender.com ./scripts/deploy-web.sh`
4. **Keep-awake:** set the repository variable `SUKAT_API_URL`, and
   [keep-awake.yml](.github/workflows/keep-awake.yml) pings the API's health
   URL every 10 minutes. That URL never touches the database, so Neon still
   sleeps when nobody is around.

## Where to look

| | |
|---|---|
| `backend/survey/models.py` | Data model, constraints, summary tables |
| `backend/survey/seed.py` | Data generator: trends, brand appeal, `COPY` bulk load |
| `backend/survey/summaries.py` | Summary rebuild in plain SQL |
| `backend/survey/metrics.py` | Every number on the dashboard, from either source |
| `backend/survey/stats.py` | Significance tests |
| `backend/survey/weighting.py` | Rim weighting and effective base |
| `backend/survey/comments.py`, `verbatims.py` | Comment coding, full-text search |
| `backend/survey/importer.py` | Monthly CSV import (validate, `COPY`, re-weight, rebuild) |
| `backend/survey/api/caching.py` | Response cache keyed by data version |
| `backend/survey/signals.py`, `alerts.py` | `wave_loaded` signal and watched-brand alerts |
| `backend/survey/api/` | Serializers, views, URLs, rate limits |
| `frontend/src/router.ts`, `filters.ts` | URL state |
| `frontend/src/components/` | Pages and charts |
| `docs/performance.md` | Measured timings and query plans |
