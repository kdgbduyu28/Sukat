"""What the backend looks like right now: data, tables, summaries, imports, cache.

Row counts come from Postgres' own statistics (pg_class.reltuples, which
ANALYZE refreshes after every load), not COUNT(*): counting ten million
ratings takes seconds, the estimate takes microseconds and is within a
fraction of a percent (ANALYZE samples the table).
"""

from __future__ import annotations

from django.conf import settings
from django.db import connection
from django.db.models import Sum

from .api import caching
from .models import ImportJob, RespondentSummary, SummaryBuild, Wave

TABLES = {
    "survey_respondent": "Respondents (raw)",
    "survey_brandrating": "Brand ratings (raw)",
    "survey_comment": "Comments (raw)",
    "survey_respondentsummary": "Respondent summary",
    "survey_ratingsummary": "Rating summary",
    "survey_switchingsummary": "Switching summary",
}


def status() -> dict:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT pg_database_size(current_database()), current_setting('server_version')"
        )
        db_bytes, version = cur.fetchone()
        cur.execute(
            "SELECT c.relname, GREATEST(c.reltuples, 0)::bigint, pg_total_relation_size(c.oid)"
            " FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = current_schema() AND c.relname = ANY(%s)",
            [list(TABLES)],
        )
        found = {name: (rows, size) for name, rows, size in cur.fetchall()}

    build = SummaryBuild.objects.order_by("-id").first()
    latest = Wave.objects.order_by("-month").first()
    return {
        "database": {
            "size_bytes": db_bytes,
            "postgres": version.split(" ")[0],
            "engine": "PostgreSQL",
        },
        "tables": [
            {
                "table": name,
                "label": label,
                "rows": found.get(name, (0, 0))[0],
                "size_bytes": found.get(name, (0, 0))[1],
            }
            for name, label in TABLES.items()
        ],
        "data": {
            "waves": Wave.objects.count(),
            "latest_wave": latest.label if latest else None,
            "respondents": RespondentSummary.objects.aggregate(n=Sum("respondents"))["n"] or 0,
        },
        "summaries": {
            "version": build.id if build else 0,
            "built_at": build.built_at if build else None,
            "respondent_rows": build.respondent_rows if build else 0,
            "rating_rows": build.rating_rows if build else 0,
        },
        "imports": [
            {
                "month": job.month.strftime("%Y-%m"),
                "status": job.status,
                "rows": job.rows,
                "seconds": job.seconds,
                "created_at": job.created_at,
            }
            for job in ImportJob.objects.order_by("-created_at")[:5]
        ],
        "cache": {
            **caching.stats(),
            "backend": settings.CACHES["default"]["BACKEND"].rsplit(".", 1)[-1],
        },
    }
