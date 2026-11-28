import pytest

from survey.comments import code_comment, generate_comment
from survey.metrics import MetricFilters
from survey.models import SEARCH_VECTOR, Comment
from survey.tests.conftest import SESSION_RESPONDENTS
from survey.verbatims import verbatims

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "text, theme",
    [
        ("Public charging is a nightmare and the range drops in winter", "range"),
        ("The dealer never calls back", "dealer"),
        ("Too expensive to insure", "price"),
        ("Sat nav is useless", "tech"),
        ("It's fine", "other"),
    ],
)
def test_coder(text, theme):
    assert code_comment(text) == theme


def test_generated_comments_fit_the_score():
    import random

    rng = random.Random(1)
    good = [generate_comment(rng, 10, "35-44", "petrol", "Arden") for _ in range(400)]
    bad = [generate_comment(rng, 2, "35-44", "petrol", "Arden") for _ in range(400)]
    good, bad = [c for c in good if c], [c for c in bad if c]
    assert 60 < len(good) < 140
    assert not set(good) & set(bad)  # praise and complaints never share a sentence


def test_seed_writes_a_quarter_comments():
    share = Comment.objects.count() / SESSION_RESPONDENTS
    assert 0.2 < share < 0.3


def test_themes_add_up_and_carry_nps():
    result = verbatims(MetricFilters())
    assert result["total"] == Comment.objects.count()
    assert sum(t["n"] for t in result["themes"]) == result["total"]
    assert round(sum(t["pct"] for t in result["themes"])) == 100
    assert len(result["items"]) == 20


def test_full_text_search_stems_and_ranks():
    result = verbatims(MetricFilters(), q="charged")  # stems to "charg"
    assert result["total"] > 0
    assert all("charg" in item["text"].lower() for item in result["items"])
    excluded = verbatims(MetricFilters(), q="charging -winter")
    assert all("winter" not in item["text"].lower() for item in excluded["items"])


def test_sentiment_theme_and_profile_filters():
    detractors = verbatims(
        MetricFilters(fuel_types=("electric",)), sentiment="detractor", theme="range", limit=50
    )
    assert detractors["matching"] <= detractors["total"]
    for item in detractors["items"]:
        assert item["nps"] <= 6 and item["theme"] == "range" and item["fuel_type"] == "electric"


def test_search_uses_the_gin_index():
    from django.db import connection

    qs = Comment.objects.annotate(search=SEARCH_VECTOR).filter(search="charging")
    sql, params = qs.query.sql_with_params()
    with connection.cursor() as cur:
        # The test table is tiny, so a scan would win; switch scans off to
        # see whether the index can be used at all.
        cur.execute("SET enable_seqscan = off")
        cur.execute(f"EXPLAIN {sql}", params)
        plan = "\n".join(row[0] for row in cur.fetchall())
        cur.execute("SET enable_seqscan = on")
    assert "comment_search" in plan


def test_only_plug_in_drivers_talk_about_charging():
    talk = Comment.objects.filter(theme="range").exclude(
        respondent__fuel_type__in=("electric", "plugin_hybrid")
    )
    assert not talk.exists()
