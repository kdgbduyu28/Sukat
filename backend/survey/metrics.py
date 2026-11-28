"""Every number on the dashboard is computed here.

Each metric can be answered from two places:

* "raw":     the full respondent and rating tables (exact, slower at scale)
* "summary": the pre-aggregated tables (same answer, far fewer rows)

The integrity tests check that both give identical results. The API uses
the summary tables whenever they can answer the question ("auto"), and says
which one it used.

One rule decides it: the rating summary has no current-brand column (it
counts ratings, not owners), so a rating metric filtered by "people who
drive brand X" has to go to the raw tables.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import date
from typing import Literal

from django.db.models import Count, F, Q, QuerySet, Sum

from .choices import AgeBand, FuelType, Gender, Region
from .models import Brand, BrandRating, RatingSummary, Respondent, RespondentSummary
from .stats import LOW_BASE_THRESHOLD, is_significant, nps_z, proportion_z

Source = Literal["raw", "summary"]
RequestedSource = Literal["auto", "raw", "summary"]
Dimension = Literal["age_band", "gender", "region", "fuel_type"]

DIMENSION_CHOICES = {
    "age_band": AgeBand,
    "gender": Gender,
    "region": Region,
    "fuel_type": FuelType,
}


@dataclass(frozen=True)
class MetricFilters:
    """Who to include. Empty means "everyone"."""

    wave_from: date | None = None
    wave_to: date | None = None
    age_bands: tuple[str, ...] = ()
    genders: tuple[str, ...] = ()
    regions: tuple[str, ...] = ()
    fuel_types: tuple[str, ...] = ()
    current_brands: tuple[str, ...] = ()  # brand slugs: "people who drive X"


@dataclass
class Result:
    data: list[dict]
    n: int  # respondents behind the numbers
    source: Source


class SourceUnavailable(Exception):
    """The summary tables were requested but can't answer this question."""


def is_low_base(n: int) -> bool:
    return n < LOW_BASE_THRESHOLD


def nps_score(promoters: int, detractors: int, n: int) -> float | None:
    """Net Promoter Score: % promoters (9-10) minus % detractors (0-6).

    Ranges from -100 (all detractors) to +100 (all promoters). Passives (7-8)
    count in the total but on neither side.
    """
    if n == 0:
        return None
    return round(100 * (promoters - detractors) / n, 1)


def _pct(part: int, whole: int) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def resolve_source(requested: RequestedSource, f: MetricFilters, uses_ratings: bool) -> Source:
    summary_possible = not (uses_ratings and f.current_brands)
    if requested == "raw":
        return "raw"
    if requested == "summary" and not summary_possible:
        raise SourceUnavailable(
            "The rating summary can't filter by current brand; use source=raw or auto."
        )
    return "summary" if summary_possible else "raw"


def apply_filters(qs: QuerySet, f: MetricFilters, prefix: str = "") -> QuerySet:
    """Filter any table that has the profile columns.

    `prefix` reaches the columns through a relation, e.g. "respondent__" when
    filtering raw ratings by who gave them.
    """
    conditions = {}
    if f.wave_from:
        conditions[f"{prefix}wave__month__gte"] = f.wave_from
    if f.wave_to:
        conditions[f"{prefix}wave__month__lte"] = f.wave_to
    if f.age_bands:
        conditions[f"{prefix}age_band__in"] = f.age_bands
    if f.genders:
        conditions[f"{prefix}gender__in"] = f.genders
    if f.regions:
        conditions[f"{prefix}region__in"] = f.regions
    if f.fuel_types:
        conditions[f"{prefix}fuel_type__in"] = f.fuel_types
    if f.current_brands:
        conditions[f"{prefix}current_brand__slug__in"] = f.current_brands
    return qs.filter(**conditions)


# --- building blocks: the same totals from either source --------------------


def _respondents(f: MetricFilters, source: Source) -> QuerySet:
    model = Respondent if source == "raw" else RespondentSummary
    return apply_filters(model.objects.all(), f)


def _respondent_totals(source: Source) -> dict:
    if source == "raw":
        return {
            "n": Count("id"),
            "promoters": Count("id", filter=Q(nps__gte=9)),
            "detractors": Count("id", filter=Q(nps__lte=6)),
        }
    return {"n": Sum("respondents"), "promoters": Sum("promoters"), "detractors": Sum("detractors")}


def _ratings(f: MetricFilters, source: Source) -> tuple[QuerySet, str]:
    """Filtered ratings plus the prefix that reaches their profile columns."""
    if source == "raw":
        return apply_filters(BrandRating.objects.all(), f, prefix="respondent__"), "respondent__"
    return apply_filters(RatingSummary.objects.all(), f), ""


def _rating_totals(source: Source) -> dict:
    if source == "raw":
        return {
            "shown": Count("id"),
            "aware": Count("id", filter=Q(aware=True)),
            "considered": Count("id", filter=Q(considered=True)),
            "preferred": Count("id", filter=Q(preferred=True)),
        }
    return {
        "shown": Sum("shown"),
        "aware": Sum("aware"),
        "considered": Sum("considered"),
        "preferred": Sum("preferred"),
    }


def _count_respondents(f: MetricFilters, source: Source) -> int:
    totals = _respondents(f, source).aggregate(**{"n": _respondent_totals(source)["n"]})
    return totals["n"] or 0


# --- metrics ------------------------------------------------------------------


def base_size(f: MetricFilters, source: RequestedSource = "auto") -> Result:
    resolved = resolve_source(source, f, uses_ratings=False)
    return Result(data=[], n=_count_respondents(f, resolved), source=resolved)


def nps_trend(
    f: MetricFilters, brands: tuple[str, ...] = (), source: RequestedSource = "auto"
) -> Result:
    """NPS per survey month for each brand people drive.

    With no brands given, shows the five brands with the most owners.
    """
    resolved = resolve_source(source, f, uses_ratings=False)
    qs = _respondents(f, resolved)
    totals = _respondent_totals(resolved)

    if not brands:
        top = (
            qs.values("current_brand__slug")
            .annotate(n=totals["n"])
            .order_by("-n", "current_brand__slug")[:5]
        )
        brands = tuple(row["current_brand__slug"] for row in top)

    rows = (
        qs.filter(current_brand__slug__in=brands)
        .values("wave__month", "current_brand__slug")
        .annotate(**totals)
        .order_by("wave__month", "current_brand__slug")
    )
    data = []
    previous: dict[str, dict] = {}  # each brand's last month seen so far
    for row in rows:
        brand = row["current_brand__slug"]
        point = {
            "wave": row["wave__month"].strftime("%Y-%m"),
            "brand": brand,
            "nps": nps_score(row["promoters"], row["detractors"], row["n"]),
            "n": row["n"],
            # Each point is one brand in one month, often far fewer people
            # than the whole chart, so every point carries its own warning.
            "low_base": is_low_base(row["n"]),
        }
        point.update(_nps_change(row, previous.get(brand)))
        previous[brand] = {**row, "wave": point["wave"], "nps": point["nps"]}
        data.append(point)
    return Result(data=data, n=sum(row["n"] for row in data), source=resolved)


def _nps_change(row: dict, before: dict | None) -> dict:
    """How this month's NPS moved since the brand's previous month, and is it real?

    "Previous" is the last month that brand had any respondents, which is
    usually last month but can be earlier under tight filters; `vs_wave`
    says which one.
    """
    if before is None:
        return {"change": None, "significant": False, "vs_wave": None}
    z = nps_z(
        row["promoters"], row["detractors"], row["n"],
        before["promoters"], before["detractors"], before["n"],
    )
    now = nps_score(row["promoters"], row["detractors"], row["n"])
    return {
        "change": round(now - before["nps"], 1),
        "significant": is_significant(z, row["n"], before["n"]),
        "vs_wave": before["wave"],
    }


def funnel(f: MetricFilters, source: RequestedSource = "auto") -> Result:
    """Awareness → consideration → preference for every rated brand.

    Percentages are of the people who were shown that brand.
    """
    resolved = resolve_source(source, f, uses_ratings=True)
    qs, _ = _ratings(f, resolved)
    rows = qs.values("rated_brand__slug", "rated_brand__name").annotate(**_rating_totals(resolved))
    data = [
        {
            "brand": row["rated_brand__slug"],
            "name": row["rated_brand__name"],
            "shown": row["shown"],
            "considered": row["considered"],  # the count, for significance tests
            "aware_pct": _pct(row["aware"], row["shown"]),
            "considered_pct": _pct(row["considered"], row["shown"]),
            "preferred_pct": _pct(row["preferred"], row["shown"]),
        }
        for row in rows
    ]
    data.sort(key=lambda row: (-row["considered_pct"], row["brand"]))
    return Result(data=data, n=_count_respondents(f, resolved), source=resolved)


def breakdown(
    f: MetricFilters,
    metric: Literal["nps", "consideration"],
    by: Dimension,
    brand: str | None = None,
    source: RequestedSource = "auto",
) -> Result:
    """One metric split by one profile dimension (age band, region, ...).

    * nps:           NPS of people who drive `brand` (or everyone, if no brand)
    * consideration: % of people shown `brand` who would consider it
    """
    if by not in DIMENSION_CHOICES:
        raise ValueError(f"Unknown dimension: {by}")

    if metric == "consideration":
        if not brand:
            raise ValueError("consideration needs a brand")
        resolved = resolve_source(source, f, uses_ratings=True)
        qs, prefix = _ratings(f, resolved)
        totals = _rating_totals(resolved)
        rows = (
            qs.filter(rated_brand__slug=brand)
            .values(segment=F(f"{prefix}{by}"))
            .annotate(shown=totals["shown"], considered=totals["considered"])
        )
        by_segment = {
            row["segment"]: (_pct(row["considered"], row["shown"]), row["shown"]) for row in rows
        }
    elif metric == "nps":
        resolved = resolve_source(source, f, uses_ratings=False)
        # `brand` narrows to its drivers *within* any current-brand filter
        # already set: intersect, don't replace. "Velora drivers among Arden
        # drivers" is nobody, so every segment comes back empty.
        nobody = bool(brand and f.current_brands and brand not in f.current_brands)
        if brand:
            f = dataclasses.replace(f, current_brands=(brand,))
        by_segment = {}
        if not nobody:
            rows = (
                _respondents(f, resolved)
                .values(segment=F(by))
                .annotate(**_respondent_totals(resolved))
            )
            by_segment = {
                row["segment"]: (nps_score(row["promoters"], row["detractors"], row["n"]), row["n"])
                for row in rows
            }
    else:
        raise ValueError(f"Unknown metric: {metric}")

    # Every segment in its natural order, including empty ones, so the chart
    # axis doesn't jump around as filters change.
    data = []
    for choice in DIMENSION_CHOICES[by]:
        value, n = by_segment.get(choice.value, (None, 0))
        data.append({"segment": choice.value, "value": value, "n": n, "low_base": is_low_base(n)})
    return Result(data=data, n=sum(row["n"] for row in data), source=resolved)


def brand_nps(f: MetricFilters, source: RequestedSource = "auto") -> Result:
    """NPS of each brand from its own drivers, biggest brands first."""
    resolved = resolve_source(source, f, uses_ratings=False)
    rows = (
        _respondents(f, resolved)
        .values("current_brand__slug", "current_brand__name")
        .annotate(**_respondent_totals(resolved))
    )
    data = [
        {
            "brand": row["current_brand__slug"],
            "name": row["current_brand__name"],
            "nps": nps_score(row["promoters"], row["detractors"], row["n"]),
            "n": row["n"],
            "promoters": row["promoters"],
            "detractors": row["detractors"],
            "low_base": is_low_base(row["n"]),
        }
        for row in rows
    ]
    data.sort(key=lambda row: (-row["n"], row["brand"]))
    return Result(data=data, n=sum(row["n"] for row in data), source=resolved)


def funnel_trend(f: MetricFilters, brand: str, source: RequestedSource = "auto") -> Result:
    """One brand's funnel per survey month, flagging real moves in consideration."""
    resolved = resolve_source(source, f, uses_ratings=True)
    qs, _ = _ratings(f, resolved)
    prefix = "respondent__" if resolved == "raw" else ""
    rows = (
        qs.filter(rated_brand__slug=brand)
        .values(month=F(f"{prefix}wave__month"))
        .annotate(**_rating_totals(resolved))
        .order_by("month")
    )
    data = []
    before = None
    for row in rows:
        point = {
            "wave": row["month"].strftime("%Y-%m"),
            "shown": row["shown"],
            "aware_pct": _pct(row["aware"], row["shown"]),
            "considered_pct": _pct(row["considered"], row["shown"]),
            "preferred_pct": _pct(row["preferred"], row["shown"]),
            "low_base": is_low_base(row["shown"]),
            "change": None,
            "significant": False,
            "vs_wave": None,
        }
        if before is not None:
            z = proportion_z(row["considered"], row["shown"], before["considered"], before["shown"])
            point["change"] = round(point["considered_pct"] - before["considered_pct"], 1)
            point["significant"] = is_significant(z, row["shown"], before["shown"])
            point["vs_wave"] = before["wave"]
        before = {**row, "wave": point["wave"], "considered_pct": point["considered_pct"]}
        data.append(point)
    # Everyone shown the brand once per survey, so "shown" counts people.
    return Result(data=data, n=sum(row["shown"] for row in data), source=resolved)


def driver_profile(f: MetricFilters, brand: str, source: RequestedSource = "auto") -> Result:
    """Who drives `brand`, against everyone matching the filters.

    For each dimension (age, gender, region, fuel), each segment's share of
    the brand's drivers next to its share of the whole market. A segment
    much bigger among drivers than in the market is where the brand is strong.
    """
    resolved = resolve_source(source, f, uses_ratings=False)
    # Same rule as `breakdown`: narrow to the brand within any current-brand
    # filter, so asking about Velora while filtered to Arden drivers is nobody.
    nobody = bool(f.current_brands and brand not in f.current_brands)
    drivers_filter = dataclasses.replace(f, current_brands=(brand,))
    totals = {"n": _respondent_totals(resolved)["n"]}

    data = []
    drivers_total = 0
    for dimension, choices in DIMENSION_CHOICES.items():
        market = {
            row["segment"]: row["n"]
            for row in _respondents(f, resolved).values(segment=F(dimension)).annotate(**totals)
        }
        drivers = {}
        if not nobody:
            drivers = {
                row["segment"]: row["n"]
                for row in _respondents(drivers_filter, resolved)
                .values(segment=F(dimension))
                .annotate(**totals)
            }
        drivers_total = sum(drivers.values())
        market_total = sum(market.values())
        for choice in choices:
            n = drivers.get(choice.value, 0)
            data.append(
                {
                    "dimension": dimension,
                    "segment": choice.value,
                    "drivers_pct": _pct(n, drivers_total),
                    "market_pct": _pct(market.get(choice.value, 0), market_total),
                    "n": n,
                }
            )
    return Result(data=data, n=drivers_total, source=resolved)


def compare(a: MetricFilters, b: MetricFilters, source: RequestedSource = "auto") -> dict:
    """Two groups side by side: consideration and NPS for every brand.

    Each difference is A minus B, flagged when it is statistically real.
    Returns the rows plus each group's own Result metadata.
    """
    funnel_a, funnel_b = funnel(a, source), funnel(b, source)
    nps_a, nps_b = brand_nps(a, source), brand_nps(b, source)
    by_brand = {
        "funnel_a": {row["brand"]: row for row in funnel_a.data},
        "funnel_b": {row["brand"]: row for row in funnel_b.data},
        "nps_a": {row["brand"]: row for row in nps_a.data},
        "nps_b": {row["brand"]: row for row in nps_b.data},
    }
    empty_funnel = {"shown": 0, "considered": 0, "considered_pct": 0.0}
    empty_nps = {"nps": None, "n": 0, "promoters": 0, "detractors": 0}

    data = []
    for slug, name in Brand.objects.values_list("slug", "name"):
        fa = by_brand["funnel_a"].get(slug, empty_funnel)
        fb = by_brand["funnel_b"].get(slug, empty_funnel)
        na = by_brand["nps_a"].get(slug, empty_nps)
        nb = by_brand["nps_b"].get(slug, empty_nps)
        consider_z = proportion_z(fa["considered"], fa["shown"], fb["considered"], fb["shown"])
        nps_diff_z = nps_z(
            na["promoters"], na["detractors"], na["n"], nb["promoters"], nb["detractors"], nb["n"]
        )
        both_nps = na["nps"] is not None and nb["nps"] is not None
        data.append(
            {
                "brand": slug,
                "name": name,
                "a": {"considered_pct": fa["considered_pct"], "shown": fa["shown"],
                      "nps": na["nps"], "n": na["n"]},
                "b": {"considered_pct": fb["considered_pct"], "shown": fb["shown"],
                      "nps": nb["nps"], "n": nb["n"]},
                "consider_diff": round(fa["considered_pct"] - fb["considered_pct"], 1),
                "consider_significant": is_significant(consider_z, fa["shown"], fb["shown"]),
                "nps_diff": round(na["nps"] - nb["nps"], 1) if both_nps else None,
                "nps_significant": is_significant(nps_diff_z, na["n"], nb["n"]),
            }
        )
    data.sort(key=lambda row: (-abs(row["consider_diff"]), row["brand"]))
    return {"data": data, "a": funnel_a, "b": funnel_b}


def respondents_queryset(f: MetricFilters) -> QuerySet:
    """Raw respondents behind the current filters, for the table view."""
    # select_related joins wave and brand in the same query (avoids N+1).
    return apply_filters(Respondent.objects.select_related("wave", "current_brand"), f)
