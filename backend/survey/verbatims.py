"""Read and count what people wrote, under the same filters as every chart.

* themes: how many comments fall in each coded theme, and the NPS of the
  people who wrote them ("people who mention the dealer score -41");
* items: the comments themselves, best match first when searching.

Search is Postgres full-text search: `websearch` syntax, so `charging -slow`
and `"sat nav"` work as people expect, English stemming ("charging" matches
"charge"), ranked by ts_rank. The SearchVector expression is the same one
the GIN index is built on (models.SEARCH_VECTOR), which is what lets
Postgres use the index instead of reading every comment.

Comments are read from the raw tables (there is no comment summary), and
counted unweighted: they're for reading, not for sizing the market.
"""

from __future__ import annotations

from typing import Literal

from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db.models import Count, Q, QuerySet

from .metrics import MetricFilters, apply_filters, nps_score
from .models import SEARCH_VECTOR, Comment

Sentiment = Literal["promoter", "passive", "detractor"]
SENTIMENT = {
    "promoter": Q(respondent__nps__gte=9),
    "passive": Q(respondent__nps__gte=7, respondent__nps__lte=8),
    "detractor": Q(respondent__nps__lte=6),
}


def comments(
    f: MetricFilters, q: str = "", sentiment: Sentiment | None = None
) -> tuple[QuerySet, SearchQuery | None]:
    qs = apply_filters(Comment.objects.all(), f, prefix="respondent__")
    if sentiment:
        qs = qs.filter(SENTIMENT[sentiment])
    query = None
    if q.strip():
        query = SearchQuery(q, config="english", search_type="websearch")
        qs = qs.annotate(search=SEARCH_VECTOR).filter(search=query)
    return qs, query


def verbatims(
    f: MetricFilters,
    q: str = "",
    theme: str | None = None,
    sentiment: Sentiment | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    qs, query = comments(f, q, sentiment)

    # Themes are counted before the theme filter, so the list still shows
    # every theme's share while one is picked.
    counted = qs.values("theme").annotate(
        n=Count("pk"),
        promoters=Count("pk", filter=SENTIMENT["promoter"]),
        detractors=Count("pk", filter=SENTIMENT["detractor"]),
    )
    total = sum(row["n"] for row in counted)
    labels = dict(Comment.Theme.choices)
    themes = sorted(
        (
            {
                "theme": row["theme"],
                "label": labels.get(row["theme"], row["theme"]),
                "n": row["n"],
                "pct": round(100 * row["n"] / total, 1) if total else 0.0,
                "nps": nps_score(row["promoters"], row["detractors"], row["n"]),
            }
            for row in counted
        ),
        key=lambda row: (-row["n"], row["theme"]),
    )

    if theme:
        qs = qs.filter(theme=theme)
    matching = qs.count() if theme else total
    if query is not None:
        qs = qs.annotate(rank=SearchRank(SEARCH_VECTOR, query)).order_by("-rank", "-pk")
    else:
        qs = qs.order_by("-pk")  # newest first: ids grow with each month loaded
    page = qs.select_related("respondent__wave", "respondent__current_brand")[
        offset : offset + limit
    ]
    items = [
        {
            "id": c.pk,
            "text": c.text,
            "theme": c.theme,
            "nps": c.respondent.nps,
            "brand": c.respondent.current_brand.slug,
            "brand_name": c.respondent.current_brand.name,
            "wave": c.respondent.wave.label,
            "age_band": c.respondent.age_band,
            "gender": c.respondent.gender,
            "region": c.respondent.region,
            "fuel_type": c.respondent.fuel_type,
        }
        for c in page
    ]
    return {"themes": themes, "items": items, "total": total, "matching": matching}
