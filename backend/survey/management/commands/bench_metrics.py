"""Time each dashboard metric on the raw tables vs the summary tables.

    python manage.py bench_metrics --runs 5
    python manage.py bench_metrics --explain      # also print query plans

Prints a Markdown table (median of N runs, after one warm-up run) that goes
straight into docs/performance.md.
"""

import statistics
import time
from datetime import date

from django.core.management.base import BaseCommand
from django.db import connection

from survey import metrics
from survey.metrics import MetricFilters

FILTER_SETS = {
    "everyone": MetricFilters(),
    "last 12 months, London, 25–44": MetricFilters(
        wave_from=date(2025, 12, 1), age_bands=("25-34", "35-44"), regions=("london",)
    ),
}

CASES = [
    ("NPS trend", lambda f, s: metrics.nps_trend(f, source=s)),
    ("Brand funnel", lambda f, s: metrics.funnel(f, source=s)),
    ("NPS by region", lambda f, s: metrics.breakdown(f, "nps", "region", source=s)),
    (
        "Consideration by age",
        lambda f, s: metrics.breakdown(f, "consideration", "age_band", brand="velora", source=s),
    ),
]


def _median_ms(fn, runs: int) -> float:
    fn()  # warm-up: fills Postgres' cache so we time queries, not disk reads
    timings = []
    for _ in range(runs):
        started = time.perf_counter()
        fn()
        timings.append((time.perf_counter() - started) * 1000)
    return statistics.median(timings)


def _capture_sql(fn) -> list[tuple[str, tuple]]:
    """Run fn and return every SQL statement it sent, with its parameters."""
    captured = []

    def wrapper(execute, sql, params, many, context):
        captured.append((sql, params))
        return execute(sql, params, many, context)

    with connection.execute_wrapper(wrapper):
        fn()
    return captured


class Command(BaseCommand):
    help = "Benchmark dashboard metrics on raw vs summary tables."

    def add_arguments(self, parser):
        parser.add_argument("--runs", type=int, default=5)
        parser.add_argument("--explain", action="store_true", help="Print EXPLAIN ANALYZE plans.")

    def handle(self, *args, runs, explain, **options):
        out = self.stdout.write
        for label, f in FILTER_SETS.items():
            out(f"\n### Filters: {label}\n")
            out("| Metric | Raw tables (ms) | Summary tables (ms) | Faster by |")
            out("|---|---:|---:|---:|")
            for name, case in CASES:
                raw = _median_ms(lambda case=case, f=f: case(f, "raw"), runs)
                summary = _median_ms(lambda case=case, f=f: case(f, "summary"), runs)
                out(f"| {name} | {raw:,.1f} | {summary:,.1f} | {raw / summary:,.0f}× |")

        owners = MetricFilters(current_brands=("velora",))
        raw = _median_ms(lambda: metrics.funnel(owners), runs)
        out("\n### Funnel for people who drive Velora (summary can't answer → raw)\n")
        out(f"Median {raw:,.1f} ms (source: {metrics.funnel(owners).source})")

        if explain:
            for name, case in CASES[:2]:
                for source in ("raw", "summary"):
                    statements = _capture_sql(lambda case=case, s=source: case(MetricFilters(), s))
                    # A metric may send a small helper query too (e.g. the base
                    # size); the main aggregation is the longest statement.
                    sql, params = max(statements, key=lambda s: len(s[0]))
                    with connection.cursor() as cur:
                        cur.execute(f"EXPLAIN (ANALYZE, BUFFERS) {sql}", params)
                        plan = "\n".join(row[0] for row in cur.fetchall())
                    out(f"\n#### EXPLAIN ANALYZE: {name}, {source}\n\n```\n{plan}\n```")
