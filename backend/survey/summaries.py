"""Rebuild the pre-aggregated summary tables from the raw survey data.

Why summaries: a dashboard query over ~10M ratings has to read every
matching row. The summary tables hold one row per
(wave, brand, age band, gender, region, fuel type) combination instead, a
grid of at most ~500k cells that stays the same size however many
respondents are added. Dashboards read the grid, so they stay fast as the
raw data grows.

Why plain SQL: `INSERT ... SELECT ... GROUP BY` does the whole aggregation
inside Postgres. Doing it through the ORM would mean pulling millions of rows
into Python just to count them.

In production this would run after every data load (from a cron job or a
Celery task); here `seed_database` calls it at the end.
"""

from django.db import connection, transaction

from .models import SummaryBuild

_DIMENSIONS = "wave_id, age_band, gender, region, fuel_type"

RESPONDENT_SUMMARY_SQL = f"""
INSERT INTO survey_respondentsummary
    ({_DIMENSIONS}, current_brand_id, respondents, promoters, detractors, satisfaction_sum,
     weight_sum, weight_sq_sum, weighted_promoters, weighted_detractors,
     weighted_satisfaction, in_market, weighted_in_market)
SELECT {_DIMENSIONS}, current_brand_id,
       COUNT(*),
       COUNT(*) FILTER (WHERE nps >= 9),   -- promoters score 9-10
       COUNT(*) FILTER (WHERE nps <= 6),   -- detractors score 0-6
       SUM(satisfaction),
       SUM(weight),                         -- the same counts, each person counted as their weight
       SUM(weight * weight),                -- for the effective base size
       COALESCE(SUM(weight) FILTER (WHERE nps >= 9), 0),
       COALESCE(SUM(weight) FILTER (WHERE nps <= 6), 0),
       SUM(weight * satisfaction),
       COUNT(*) FILTER (WHERE intent = '0-6m'),  -- in the market: buying within 6 months
       COALESCE(SUM(weight) FILTER (WHERE intent = '0-6m'), 0)
FROM survey_respondent
GROUP BY {_DIMENSIONS}, current_brand_id
"""

# Ratings carry no profile columns of their own, so join each rating to its
# respondent to know whose rating it is.
RATING_SUMMARY_SQL = """
INSERT INTO survey_ratingsummary
    (wave_id, age_band, gender, region, fuel_type, rated_brand_id,
     shown, aware, considered, preferred,
     weighted_shown, weighted_shown_sq, weighted_aware, weighted_considered, weighted_preferred)
SELECT r.wave_id, r.age_band, r.gender, r.region, r.fuel_type, br.rated_brand_id,
       COUNT(*),
       COUNT(*) FILTER (WHERE br.aware),
       COUNT(*) FILTER (WHERE br.considered),
       COUNT(*) FILTER (WHERE br.preferred),
       SUM(r.weight),
       SUM(r.weight * r.weight),
       COALESCE(SUM(r.weight) FILTER (WHERE br.aware), 0),
       COALESCE(SUM(r.weight) FILTER (WHERE br.considered), 0),
       COALESCE(SUM(r.weight) FILTER (WHERE br.preferred), 0)
FROM survey_brandrating br
JOIN survey_respondent r ON r.id = br.respondent_id
GROUP BY r.wave_id, r.age_band, r.gender, r.region, r.fuel_type, br.rated_brand_id
"""

# Who drives what against what they rate: only month and the two brands, so
# the matrix is a few thousand rows (see models.SwitchingSummary).
SWITCHING_SUMMARY_SQL = """
INSERT INTO survey_switchingsummary
    (wave_id, current_brand_id, rated_brand_id, shown, preferred,
     weighted_shown, weighted_shown_sq, weighted_preferred)
SELECT r.wave_id, r.current_brand_id, br.rated_brand_id,
       COUNT(*),
       COUNT(*) FILTER (WHERE br.preferred),
       SUM(r.weight),
       SUM(r.weight * r.weight),
       COALESCE(SUM(r.weight) FILTER (WHERE br.preferred), 0)
FROM survey_brandrating br
JOIN survey_respondent r ON r.id = br.respondent_id
GROUP BY r.wave_id, r.current_brand_id, br.rated_brand_id
"""


@transaction.atomic
def rebuild_summaries() -> dict[str, int]:
    """Replace the summary tables. Returns the number of rows written to each.

    It all happens in one transaction, so a dashboard never sees a
    half-built summary. TRUNCATE locks the tables, so dashboard queries wait
    for the rebuild to commit and then see the new rows. A build-and-swap
    (or REFRESH MATERIALIZED VIEW CONCURRENTLY) would avoid even that wait.
    """
    with connection.cursor() as cur:
        cur.execute(
            "TRUNCATE survey_respondentsummary, survey_ratingsummary, survey_switchingsummary"
            " RESTART IDENTITY"
        )
        cur.execute(RESPONDENT_SUMMARY_SQL)
        respondent_rows = cur.rowcount
        cur.execute(RATING_SUMMARY_SQL)
        rating_rows = cur.rowcount
        cur.execute(SWITCHING_SUMMARY_SQL)
        switching_rows = cur.rowcount
        # Refresh the planner's statistics so it picks good plans for the new data.
        cur.execute("ANALYZE survey_respondentsummary")
        cur.execute("ANALYZE survey_ratingsummary")
        cur.execute("ANALYZE survey_switchingsummary")
    # A new build = a new data version, so cached dashboard answers go stale.
    SummaryBuild.objects.create(respondent_rows=respondent_rows, rating_rows=rating_rows)
    return {
        "respondent_summary": respondent_rows,
        "rating_summary": rating_rows,
        "switching_summary": switching_rows,
    }
