"""The summary tables must always agree with the raw data they come from."""

from django.db.models import Count, Q, Sum

from survey.models import (
    BrandRating,
    RatingSummary,
    Respondent,
    RespondentSummary,
    SwitchingSummary,
)
from survey.seed import seed_database
from survey.summaries import rebuild_summaries


def test_respondent_totals(db):
    totals = RespondentSummary.objects.aggregate(
        respondents=Sum("respondents"),
        promoters=Sum("promoters"),
        detractors=Sum("detractors"),
        satisfaction=Sum("satisfaction_sum"),
    )
    assert totals["respondents"] == Respondent.objects.count()
    assert totals["promoters"] == Respondent.objects.filter(nps__gte=9).count()
    assert totals["detractors"] == Respondent.objects.filter(nps__lte=6).count()
    assert totals["satisfaction"] == Respondent.objects.aggregate(s=Sum("satisfaction"))["s"]


def test_rating_totals(db):
    summary = RatingSummary.objects.aggregate(
        shown=Sum("shown"),
        aware=Sum("aware"),
        considered=Sum("considered"),
        preferred=Sum("preferred"),
    )
    raw = BrandRating.objects.aggregate(
        shown=Count("id"),
        aware=Count("id", filter=Q(aware=True)),
        considered=Count("id", filter=Q(considered=True)),
        preferred=Count("id", filter=Q(preferred=True)),
    )
    assert summary == raw


def test_rebuild_reports_row_counts(db):
    counts = rebuild_summaries()
    assert counts == {
        "respondent_summary": RespondentSummary.objects.count(),
        "rating_summary": RatingSummary.objects.count(),
        "switching_summary": SwitchingSummary.objects.count(),
    }
    assert counts["respondent_summary"] > 0


def test_seed_rebuilds_summaries(db):
    # Re-seeding must never leave summaries describing the old data.
    seed_database(respondents=500, seed=3)
    assert RespondentSummary.objects.aggregate(n=Sum("respondents"))["n"] == 500
    assert RatingSummary.objects.aggregate(n=Sum("shown"))["n"] == 5000
