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

Weighting (see weighting.py): with `weighted=True` every percentage and NPS
counts each respondent as their survey weight. Two sizes are kept apart:

* `n`, the real number of people, decides the low-base warning;
* the effective base, (Σw)² / Σw², is what significance tests use, because
  uneven weights make results noisier, as if fewer people had answered.

So weighted counts are rescaled to the effective base ("effective counts"):
their percentages are the weighted percentages, and their size is the
effective base. Unweighted, effective counts are simply the head counts.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import date
from typing import Literal

from django.db.models import Count, F, Q, QuerySet, Sum

from .choices import AgeBand, FuelType, Gender, Region
from .models import (
    Brand,
    BrandRating,
    RatingSummary,
    Respondent,
    RespondentSummary,
    SwitchingSummary,
    Wave,
)
from .stats import (
    LOW_BASE_THRESHOLD,
    is_significant,
    nps_moe,
    nps_z,
    proportion_moe,
    proportion_z,
)
from .weighting import effective_base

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
    """Who to include (empty means "everyone"), and whether to weight."""

    wave_from: date | None = None
    wave_to: date | None = None
    age_bands: tuple[str, ...] = ()
    genders: tuple[str, ...] = ()
    regions: tuple[str, ...] = ()
    fuel_types: tuple[str, ...] = ()
    current_brands: tuple[str, ...] = ()  # brand slugs: "people who drive X"
    # Not a filter (it changes how people are counted, not who), but every
    # metric needs it, so it travels with the filters.
    weighted: bool = False
    # Trends only: each point pools this many months (see _windows).
    rolling: int = 1
    # Significance marks and margins of error at 90, 95 or 99%.
    confidence: int = 95


@dataclass
class Result:
    data: list[dict]
    n: int  # respondents behind the numbers
    source: Source


class SourceUnavailable(Exception):
    """The summary tables were requested but can't answer this question."""


def is_low_base(n: int) -> bool:
    return n < LOW_BASE_THRESHOLD


def nps_score(promoters: float, detractors: float, n: float) -> float | None:
    """Net Promoter Score: % promoters (9-10) minus % detractors (0-6).

    Ranges from -100 (all detractors) to +100 (all promoters). Passives (7-8)
    count in the total but on neither side.
    """
    if n == 0:
        return None
    return round(100 * (promoters - detractors) / n, 1)


def _pct(part: float, whole: float) -> float:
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


def _respondent_totals(source: Source, weighted: bool = False) -> dict:
    if source == "raw":
        totals = {
            "n": Count("id"),
            "promoters": Count("id", filter=Q(nps__gte=9)),
            "detractors": Count("id", filter=Q(nps__lte=6)),
        }
        if weighted:
            totals |= {
                "w": Sum("weight"),
                "w_sq": Sum(F("weight") * F("weight")),
                "w_promoters": Sum("weight", filter=Q(nps__gte=9)),
                "w_detractors": Sum("weight", filter=Q(nps__lte=6)),
            }
        return totals
    totals = {
        "n": Sum("respondents"),
        "promoters": Sum("promoters"),
        "detractors": Sum("detractors"),
    }
    if weighted:
        totals |= {
            "w": Sum("weight_sum"),
            "w_sq": Sum("weight_sq_sum"),
            "w_promoters": Sum("weighted_promoters"),
            "w_detractors": Sum("weighted_detractors"),
        }
    return totals


@dataclass(frozen=True)
class NpsCounts:
    n: int  # real people
    base: float  # effective base (= n when unweighted)
    promoters: float  # effective counts
    detractors: float

    @property
    def nps(self) -> float | None:
        return nps_score(self.promoters, self.detractors, self.base)


def _nps_counts(row: dict, weighted: bool) -> NpsCounts:
    n = row["n"] or 0
    if not weighted:
        return NpsCounts(n, n, row["promoters"] or 0, row["detractors"] or 0)
    w = row["w"] or 0.0
    base = effective_base(w, row["w_sq"] or 0.0)
    scale = base / w if w else 0.0
    return NpsCounts(
        n, base, (row["w_promoters"] or 0.0) * scale, (row["w_detractors"] or 0.0) * scale
    )


def _ratings(f: MetricFilters, source: Source) -> tuple[QuerySet, str]:
    """Filtered ratings plus the prefix that reaches their profile columns."""
    if source == "raw":
        return apply_filters(BrandRating.objects.all(), f, prefix="respondent__"), "respondent__"
    return apply_filters(RatingSummary.objects.all(), f), ""


def _rating_totals(source: Source, weighted: bool = False) -> dict:
    if source == "raw":
        totals = {}
        if weighted:
            # These come first: the counts below are named "aware" and so on,
            # like the fields, and once annotated, Q(aware=True) would mean
            # the count rather than the column.
            w = "respondent__weight"
            totals |= {
                "w_shown": Sum(w),
                "w_shown_sq": Sum(F(w) * F(w)),
                "w_aware": Sum(w, filter=Q(aware=True)),
                "w_considered": Sum(w, filter=Q(considered=True)),
                "w_preferred": Sum(w, filter=Q(preferred=True)),
            }
        totals |= {
            "shown": Count("id"),
            "aware": Count("id", filter=Q(aware=True)),
            "considered": Count("id", filter=Q(considered=True)),
            "preferred": Count("id", filter=Q(preferred=True)),
        }
        return totals
    totals = {
        "shown": Sum("shown"),
        "aware": Sum("aware"),
        "considered": Sum("considered"),
        "preferred": Sum("preferred"),
    }
    if weighted:
        totals |= {
            "w_shown": Sum("weighted_shown"),
            "w_shown_sq": Sum("weighted_shown_sq"),
            "w_aware": Sum("weighted_aware"),
            "w_considered": Sum("weighted_considered"),
            "w_preferred": Sum("weighted_preferred"),
        }
    return totals


@dataclass(frozen=True)
class FunnelCounts:
    shown: int  # real people shown the brand
    base: float  # effective base
    aware: float  # effective counts
    considered: float
    preferred: float


def _funnel_counts(row: dict, weighted: bool) -> FunnelCounts:
    shown = row["shown"] or 0
    if not weighted:
        return FunnelCounts(
            shown, shown, row["aware"] or 0, row["considered"] or 0, row["preferred"] or 0
        )
    w = row["w_shown"] or 0.0
    base = effective_base(w, row["w_shown_sq"] or 0.0)
    scale = base / w if w else 0.0
    return FunnelCounts(
        shown,
        base,
        (row["w_aware"] or 0.0) * scale,
        (row["w_considered"] or 0.0) * scale,
        (row["w_preferred"] or 0.0) * scale,
    )


def _count_respondents(f: MetricFilters, source: Source) -> int:
    totals = _respondents(f, source).aggregate(n=_respondent_totals(source)["n"])
    return totals["n"] or 0


def _round(value: float) -> float:
    """Effective counts are fractional when weighted; two decimals is plenty."""
    return round(value, 2)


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
    totals = _respondent_totals(resolved, f.weighted)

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
    by_brand: dict[str, list[tuple[str, dict]]] = {}
    for row in rows:
        month, brand = row.pop("wave__month"), row.pop("current_brand__slug")
        by_brand.setdefault(brand, []).append((month.strftime("%Y-%m"), row))

    data = []
    for brand, months in by_brand.items():
        for window in _windows(months, f.rolling):
            counts = _nps_counts(window.now, f.weighted)
            point = {
                "wave": window.wave,
                "window_start": window.start,
                "brand": brand,
                "nps": counts.nps,
                "moe": nps_moe(counts.promoters, counts.detractors, counts.base, f.confidence),
                "n": counts.n,
                # Each point is one brand in one month, often far fewer people
                # than the whole chart, so every point carries its own warning.
                "low_base": is_low_base(counts.n),
            }
            before = (
                (window.before_wave, _nps_counts(window.before, f.weighted))
                if window.before is not None
                else None
            )
            point.update(_nps_change(counts, before, f.confidence))
            data.append(point)
    data.sort(key=lambda p: (p["wave"], p["brand"]))
    # Pooled windows share months, so count each month's people once.
    n = sum(row["n"] or 0 for months in by_brand.values() for _, row in months)
    return Result(data=data, n=n, source=resolved)


@dataclass(frozen=True)
class Window:
    wave: str  # the window's last month, where the point is drawn
    start: str  # its first month
    now: dict  # raw sums over the window
    before: dict | None  # raw sums over the window just before it
    before_wave: str | None


def _windows(months: list[tuple[str, dict]], size: int) -> list[Window]:
    """Pool consecutive months into rolling windows of `size`, from raw sums.

    Survey trackers often show a 3-month rolling average: three times the
    people per point, so less month-to-month noise. Each point is compared
    with the window just before it that shares no months (three months
    earlier), because overlapping windows contain the same people and a z
    test needs independent samples. With size 1 this is plain month on month.

    "Consecutive" means consecutive months that have data, as elsewhere.
    The first size - 1 months have no full window and are left out.
    """
    def pooled(end: int) -> dict:
        total: dict = {}
        for _, raw in months[end - size + 1 : end + 1]:
            total = _add(total, raw)
        return total

    windows = []
    for i in range(size - 1, len(months)):
        j = i - size
        has_before = j >= size - 1
        windows.append(Window(
            wave=months[i][0],
            start=months[i - size + 1][0],
            now=pooled(i),
            before=pooled(j) if has_before else None,
            before_wave=months[j][0] if has_before else None,
        ))
    return windows


def _nps_change(
    now: NpsCounts, before: tuple[str, NpsCounts] | None, confidence: int = 95
) -> dict:
    """How NPS moved since the brand's previous month, and is it real?

    "Previous" is the last month that brand had any respondents, which is
    usually last month but can be earlier under tight filters; `vs_wave`
    says which one.
    """
    if before is None or now.nps is None or before[1].nps is None:
        return {"change": None, "significant": False, "vs_wave": None}
    wave, then = before
    z = nps_z(now.promoters, now.detractors, now.base, then.promoters, then.detractors, then.base)
    return {
        "change": round(now.nps - then.nps, 1),
        "significant": is_significant(z, now.n, then.n, confidence),
        "vs_wave": wave,
    }


def funnel(f: MetricFilters, source: RequestedSource = "auto") -> Result:
    """Awareness → consideration → preference for every rated brand.

    Percentages are of the people who were shown that brand.
    """
    resolved = resolve_source(source, f, uses_ratings=True)
    qs, _ = _ratings(f, resolved)
    rows = qs.values("rated_brand__slug", "rated_brand__name").annotate(
        **_rating_totals(resolved, f.weighted)
    )
    data = []
    for row in rows:
        c = _funnel_counts(row, f.weighted)
        data.append(
            {
                "brand": row["rated_brand__slug"],
                "name": row["rated_brand__name"],
                "shown": c.shown,
                # Effective counts, for significance tests (see the module notes).
                "considered": _round(c.considered),
                "shown_base": _round(c.base),
                "aware_pct": _pct(c.aware, c.base),
                "considered_pct": _pct(c.considered, c.base),
                "considered_moe": proportion_moe(c.considered, c.base, f.confidence),
                "preferred_pct": _pct(c.preferred, c.base),
            }
        )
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
        rows = (
            qs.filter(rated_brand__slug=brand)
            .values(segment=F(f"{prefix}{by}"))
            .annotate(**_rating_totals(resolved, f.weighted))
        )
        by_segment = {}
        for row in rows:
            c = _funnel_counts(row, f.weighted)
            by_segment[row["segment"]] = (_pct(c.considered, c.base), c.shown)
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
                .annotate(**_respondent_totals(resolved, f.weighted))
            )
            for row in rows:
                c = _nps_counts(row, f.weighted)
                by_segment[row["segment"]] = (c.nps, c.n)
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
        .annotate(**_respondent_totals(resolved, f.weighted))
    )
    data = []
    for row in rows:
        c = _nps_counts(row, f.weighted)
        data.append(
            {
                "brand": row["current_brand__slug"],
                "name": row["current_brand__name"],
                "nps": c.nps,
                "n": c.n,
                # Effective counts, for significance tests.
                "base": _round(c.base),
                "promoters": _round(c.promoters),
                "detractors": _round(c.detractors),
                "low_base": is_low_base(c.n),
            }
        )
    data.sort(key=lambda row: (-row["n"], row["brand"]))
    return Result(data=data, n=sum(row["n"] for row in data), source=resolved)


def funnel_trend(f: MetricFilters, brand: str, source: RequestedSource = "auto") -> Result:
    """One brand's funnel per survey month, flagging real moves in consideration."""
    resolved = resolve_source(source, f, uses_ratings=True)
    qs, prefix = _ratings(f, resolved)
    rows = (
        qs.filter(rated_brand__slug=brand)
        .values(month=F(f"{prefix}wave__month"))
        .annotate(**_rating_totals(resolved, f.weighted))
        .order_by("month")
    )
    months = [(row.pop("month").strftime("%Y-%m"), row) for row in rows]
    data = []
    for window in _windows(months, f.rolling):
        c = _funnel_counts(window.now, f.weighted)
        point = {
            "wave": window.wave,
            "window_start": window.start,
            "shown": c.shown,
            "aware_pct": _pct(c.aware, c.base),
            "considered_pct": _pct(c.considered, c.base),
            "considered_moe": proportion_moe(c.considered, c.base, f.confidence),
            "preferred_pct": _pct(c.preferred, c.base),
            "low_base": is_low_base(c.shown),
            "change": None,
            "significant": False,
            "vs_wave": None,
        }
        if window.before is not None:
            then = _funnel_counts(window.before, f.weighted)
            z = proportion_z(c.considered, c.base, then.considered, then.base)
            point["change"] = round(point["considered_pct"] - _pct(then.considered, then.base), 1)
            point["significant"] = is_significant(z, c.shown, then.shown, f.confidence)
            point["vs_wave"] = window.before_wave
        data.append(point)
    # Everyone is shown a brand once per survey, so "shown" counts people;
    # pooled windows share months, so each month is counted once.
    return Result(data=data, n=sum(row["shown"] or 0 for _, row in months), source=resolved)


def driver_profile(f: MetricFilters, brand: str, source: RequestedSource = "auto") -> Result:
    """Who drives `brand`, against everyone matching the filters.

    For each dimension (age, gender, region, fuel), each segment's share of
    the brand's drivers next to its share of the whole market. A segment
    much bigger among drivers than in the market is where the brand is strong.
    Weighted, the shares are shares of weighted people.
    """
    resolved = resolve_source(source, f, uses_ratings=False)
    # Same rule as `breakdown`: narrow to the brand within any current-brand
    # filter, so asking about Velora while filtered to Arden drivers is nobody.
    nobody = bool(f.current_brands and brand not in f.current_brands)
    drivers_filter = dataclasses.replace(f, current_brands=(brand,))
    all_totals = _respondent_totals(resolved, weighted=True)
    totals = {"n": all_totals["n"], "w": all_totals["w"]}
    size = "w" if f.weighted else "n"  # what a "share" counts

    def by_segment(filters: MetricFilters, dimension: str) -> dict[str, tuple[float, int]]:
        rows = _respondents(filters, resolved).values(segment=F(dimension)).annotate(**totals)
        return {row["segment"]: (row[size] or 0, row["n"] or 0) for row in rows}

    data = []
    drivers_n = 0
    for dimension, choices in DIMENSION_CHOICES.items():
        market = by_segment(f, dimension)
        drivers = {} if nobody else by_segment(drivers_filter, dimension)
        drivers_size = sum(size for size, _ in drivers.values())
        market_size = sum(size for size, _ in market.values())
        drivers_n = sum(n for _, n in drivers.values())
        for choice in choices:
            d_size, d_n = drivers.get(choice.value, (0, 0))
            m_size, _ = market.get(choice.value, (0, 0))
            data.append(
                {
                    "dimension": dimension,
                    "segment": choice.value,
                    "drivers_pct": _pct(d_size, drivers_size),
                    "market_pct": _pct(m_size, market_size),
                    "n": d_n,
                }
            )
    return Result(data=data, n=drivers_n, source=resolved)


def compare(a: MetricFilters, b: MetricFilters, source: RequestedSource = "auto") -> dict:
    """Two groups side by side: consideration and NPS for every brand.

    Each difference is A minus B, flagged when it is statistically real.
    Returns the rows plus each group's own funnel Result (for its base size).
    """
    funnel_a, funnel_b = funnel(a, source), funnel(b, source)
    nps_a, nps_b = brand_nps(a, source), brand_nps(b, source)
    lookup = {
        "funnel_a": {row["brand"]: row for row in funnel_a.data},
        "funnel_b": {row["brand"]: row for row in funnel_b.data},
        "nps_a": {row["brand"]: row for row in nps_a.data},
        "nps_b": {row["brand"]: row for row in nps_b.data},
    }
    empty_funnel = {"shown": 0, "shown_base": 0, "considered": 0, "considered_pct": 0.0}
    empty_nps = {"nps": None, "n": 0, "base": 0, "promoters": 0, "detractors": 0}

    data = []
    for slug, name in Brand.objects.values_list("slug", "name"):
        fa = lookup["funnel_a"].get(slug, empty_funnel)
        fb = lookup["funnel_b"].get(slug, empty_funnel)
        na = lookup["nps_a"].get(slug, empty_nps)
        nb = lookup["nps_b"].get(slug, empty_nps)
        consider_z = proportion_z(
            fa["considered"], fa["shown_base"], fb["considered"], fb["shown_base"]
        )
        nps_diff_z = nps_z(
            na["promoters"], na["detractors"], na["base"],
            nb["promoters"], nb["detractors"], nb["base"],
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
                "consider_significant": is_significant(
                    consider_z, fa["shown"], fb["shown"], a.confidence
                ),
                "nps_diff": round(na["nps"] - nb["nps"], 1) if both_nps else None,
                "nps_significant": is_significant(nps_diff_z, na["n"], nb["n"], a.confidence),
            }
        )
    data.sort(key=lambda row: (-abs(row["consider_diff"]), row["brand"]))
    return {"data": data, "a": funnel_a, "b": funnel_b}


def owner_stats(f: MetricFilters, brand: str, source: RequestedSource = "auto") -> Result:
    """How a brand's drivers feel about it, next to the whole market.

    Two rows, "drivers" and "market": the NPS split (promoters, passives,
    detractors), mean satisfaction (1-5) and the share "in the market",
    expecting to buy their next car within six months, which is when owners
    can be won or lost.
    """
    resolved = resolve_source(source, f, uses_ratings=False)
    nobody = bool(f.current_brands and brand not in f.current_brands)
    groups = {"drivers": dataclasses.replace(f, current_brands=(brand,)), "market": f}
    data = []
    for group, filters in groups.items():
        row = {} if group == "drivers" and nobody else _owner_row(filters, resolved)
        data.append({"group": group, **row} if row else {"group": group, **_EMPTY_OWNERS})
    return Result(data=data, n=data[0]["n"], source=resolved)


_EMPTY_OWNERS = {
    "n": 0, "nps": None, "promoters_pct": 0.0, "passives_pct": 0.0, "detractors_pct": 0.0,
    "satisfaction": None, "in_market_pct": 0.0, "low_base": True,
}


def _owner_row(f: MetricFilters, source: Source) -> dict:
    totals = _respondent_totals(source, f.weighted)
    if source == "raw":
        totals |= {
            "satisfaction_sum": Sum("satisfaction"),
            "in_market": Count("id", filter=Q(intent="0-6m")),
        }
        if f.weighted:
            totals |= {
                "w_satisfaction": Sum(F("weight") * F("satisfaction")),
                "w_in_market": Sum("weight", filter=Q(intent="0-6m")),
            }
    else:
        totals |= {"satisfaction_sum": Sum("satisfaction_sum"), "in_market": Sum("in_market")}
        if f.weighted:
            totals |= {
                "w_satisfaction": Sum("weighted_satisfaction"),
                "w_in_market": Sum("weighted_in_market"),
            }
    row = _respondents(f, source).aggregate(**totals)
    counts = _nps_counts(row, f.weighted)
    if not counts.n:
        return {}
    if f.weighted:
        size = row["w"] or 0.0
        satisfaction, in_market = row["w_satisfaction"] or 0.0, row["w_in_market"] or 0.0
    else:
        size = counts.n
        satisfaction, in_market = row["satisfaction_sum"] or 0, row["in_market"] or 0
    promoters = _pct(counts.promoters, counts.base)
    detractors = _pct(counts.detractors, counts.base)
    return {
        "n": counts.n,
        "nps": counts.nps,
        "promoters_pct": promoters,
        "passives_pct": round(100 - promoters - detractors, 1),
        "detractors_pct": detractors,
        "satisfaction": round(satisfaction / size, 2) if size else None,
        "in_market_pct": _pct(in_market, size),
        "low_base": is_low_base(counts.n),
    }


CrosstabMetric = Literal["aware", "consideration", "preference", "nps"]
_FUNNEL_FIELD = {"aware": "aware", "consideration": "considered", "preference": "preferred"}


def _add(a: dict, b: dict, sign: int = 1) -> dict:
    """Key-wise a + b (or a - b) of the raw sums. Raw sums add up; effective bases don't."""
    return {k: (a.get(k) or 0) + sign * (b.get(k) or 0) for k in a.keys() | b.keys()}


def crosstab(
    f: MetricFilters,
    rows: Dimension,
    cols: Dimension,
    metric: CrosstabMetric,
    brand: str | None = None,
    source: RequestedSource = "auto",
) -> dict:
    """A table of one metric with one profile question down and another across.

    Market research calls these banner tables. Each cell is tested against
    the rest of the table (everyone not in that cell): "higher" or "lower"
    when the difference is significant at 95%.

    One grouped query fetches every cell as raw sums. Row, column and grand
    totals are those sums added up in Python; this is why the cells keep raw
    sums until the end, because effective bases can't be added.
    """
    if rows not in DIMENSION_CHOICES or cols not in DIMENSION_CHOICES or rows == cols:
        raise ValueError("rows and cols must be two different dimensions")
    ratings = metric != "nps"
    if ratings and not brand:
        raise ValueError(f"{metric} needs a brand")

    resolved = resolve_source(source, f, uses_ratings=ratings)
    if ratings:
        qs, prefix = _ratings(f, resolved)
        qs = qs.filter(rated_brand__slug=brand)
        totals = _rating_totals(resolved, f.weighted)
    else:
        prefix = ""
        nobody = bool(brand and f.current_brands and brand not in f.current_brands)
        if brand:
            f = dataclasses.replace(f, current_brands=(brand,))
        qs = _respondents(f, resolved)
        if nobody:
            qs = qs.none()
        totals = _respondent_totals(resolved, f.weighted)

    sums: dict[tuple[str, str], dict] = {}
    grouped = qs.values(r=F(f"{prefix}{rows}"), c=F(f"{prefix}{cols}")).annotate(**totals)
    for row in grouped:
        key = (row.pop("r"), row.pop("c"))
        sums[key] = row

    def describe(raw: dict) -> tuple[float | None, int, tuple]:
        """(value, real n, numbers for the z test) from raw sums."""
        if not raw:
            return None, 0, (0, 0, 0)
        if ratings:
            c = _funnel_counts(raw, f.weighted)
            hits = getattr(c, _FUNNEL_FIELD[metric])
            return (_pct(hits, c.base) if c.shown else None), c.shown, (hits, c.base)
        c = _nps_counts(raw, f.weighted)
        return c.nps, c.n, (c.promoters, c.detractors, c.base)

    def test(cell: dict, rest: dict) -> str | None:
        value, n, numbers = describe(cell)
        rest_value, rest_n, rest_numbers = describe(rest)
        if value is None or rest_value is None:
            return None
        z = proportion_z(*numbers, *rest_numbers) if ratings else nps_z(*numbers, *rest_numbers)
        if not is_significant(z, n, rest_n, f.confidence):
            return None
        return "higher" if value > rest_value else "lower"

    row_values = [c.value for c in DIMENSION_CHOICES[rows]]
    col_values = [c.value for c in DIMENSION_CHOICES[cols]]
    grand: dict = {}
    for raw in sums.values():
        grand = _add(grand, raw)

    cells = []
    for r in row_values:
        for c in col_values:
            raw = sums.get((r, c), {})
            value, n, _ = describe(raw)
            cells.append({
                "row": r, "col": c, "value": value, "n": n, "low_base": is_low_base(n),
                "sig": test(raw, _add(grand, raw, -1)) if raw else None,
            })

    def margin(axis: int, value: str) -> dict:
        raw: dict = {}
        for key, cell_sums in sums.items():
            if key[axis] == value:
                raw = _add(raw, cell_sums)
        total_value, n, _ = describe(raw)
        return {"value": value, "total": total_value, "n": n, "low_base": is_low_base(n),
                "sig": test(raw, _add(grand, raw, -1)) if raw else None}

    grand_value, grand_n, _ = describe(grand)
    return {
        "rows": [{"value": c.value, "label": c.label} for c in DIMENSION_CHOICES[rows]],
        "cols": [{"value": c.value, "label": c.label} for c in DIMENSION_CHOICES[cols]],
        "cells": cells,
        "row_totals": [margin(0, r) for r in row_values],
        "col_totals": [margin(1, c) for c in col_values],
        "total": {"value": grand_value, "n": grand_n},
        "source": resolved,
    }


def movers(f: MetricFilters, source: RequestedSource = "auto") -> dict:
    """Every brand, latest survey month against the month before.

    The latest month is the last one in the filtered range. It reuses
    `compare`, with "this month" as group A and "last month" as group B, so
    each change is tested exactly like a two-group comparison.
    """
    waves = Wave.objects.order_by("-month")
    if f.wave_to:
        waves = waves.filter(month__lte=f.wave_to)
    latest_two = list(waves[:2])
    if len(latest_two) < 2:
        return {"latest": None, "previous": None, "data": [], "n": 0, "source": "summary"}
    latest, previous = latest_two
    now = dataclasses.replace(f, wave_from=latest.month, wave_to=latest.month)
    before = dataclasses.replace(f, wave_from=previous.month, wave_to=previous.month)
    result = compare(now, before, source)
    data = sorted(
        result["data"],
        key=lambda row: (
            -(row["consider_significant"] or row["nps_significant"]),
            -abs(row["consider_diff"]),
            row["brand"],
        ),
    )
    return {
        "latest": latest.label,
        "previous": previous.label,
        "data": data,
        "n": result["a"].n,
        "source": result["a"].source,
    }


# Roughly how many UK adults drive a car of their own. An illustrative round
# number used only to turn a weighted share into "about N people".
UK_MOTORISTS = 36_000_000


def audience(f: MetricFilters) -> dict:
    """How big the filtered group is: people in the sample, and its weighted
    share of everyone surveyed in the same months, as an estimate of how many
    UK motorists it stands for.
    """
    everyone = MetricFilters(wave_from=f.wave_from, wave_to=f.wave_to)
    sums = {"n": Sum("respondents"), "w": Sum("weight_sum")}
    group = _respondents(f, "summary").aggregate(**sums)
    total = _respondents(everyone, "summary").aggregate(**sums)
    share = (group["w"] or 0) / total["w"] if total["w"] else 0.0
    return {
        "n": group["n"] or 0,
        "share_pct": round(100 * share, 1),
        "people": int(round(share * UK_MOTORISTS, -4)),  # to the nearest 10,000
        "population": UK_MOTORISTS,
    }


def switching(f: MetricFilters, source: RequestedSource = "auto") -> dict:
    """Loyalty and switching: for the drivers of each brand, how many prefer each brand.

    Rows are the brand people drive now, columns the brand they'd choose
    next. The diagonal is loyalty (owners who prefer their own brand); the
    rest shows where owners might go. People can name more than one
    preferred brand, so a row doesn't add up to 100%. Each percentage is of
    the drivers who were shown that brand, like the funnel.

    Each cell is tested against the drivers of every other brand (leaving out
    the column brand's own drivers): "higher" means this brand's owners lean
    towards that brand more than the rest of the market does.

    It reads the switching summary (month x brand driven x brand rated)
    when only months are filtered, and the raw ratings when a profile filter
    (age, region...) is set, because the summary doesn't keep those. The
    current-brand filter is ignored, because current brand is the rows.
    """
    f = dataclasses.replace(f, current_brands=())
    profile_filtered = bool(f.age_bands or f.genders or f.regions or f.fuel_types)
    if source == "summary" and profile_filtered:
        raise SourceUnavailable(
            "The switching summary only filters by month; use source=raw or auto."
        )
    resolved: Source = "raw" if source == "raw" or profile_filtered else "summary"
    sums = _switching_sums(f, resolved)

    def describe(raw: dict) -> tuple[float | None, FunnelCounts]:
        counts = _funnel_counts(raw, f.weighted) if raw else FunnelCounts(0, 0, 0, 0, 0)
        return (_pct(counts.preferred, counts.base) if counts.shown else None), counts

    brands = list(Brand.objects.values("slug", "name"))
    slugs = [b["slug"] for b in brands]
    column: dict[str, dict] = {}
    for (_, c), raw in sums.items():
        column[c] = _add(column.get(c, {}), raw)

    cells = []
    for r in slugs:
        for c in slugs:
            raw = sums.get((r, c), {})
            value, counts = describe(raw)
            sig = None
            if raw:
                # "Everyone else" leaves out this brand's drivers and, off the
                # diagonal, the column brand's own drivers too: owners are far
                # more loyal than anyone, so including them would make every
                # other group look as if it shunned the brand.
                rest_raw = _add(column[c], raw, -1)
                if r != c:
                    rest_raw = _add(rest_raw, sums.get((c, c), {}), -1)
                rest_value, rest = describe(rest_raw)
                if value is not None and rest_value is not None:
                    z = proportion_z(counts.preferred, counts.base, rest.preferred, rest.base)
                    if is_significant(z, counts.shown, rest.shown, f.confidence):
                        sig = "higher" if value > rest_value else "lower"
            cells.append({
                "current": r, "preferred": c, "value": value, "n": counts.shown,
                "low_base": is_low_base(counts.shown), "sig": sig,
            })

    owners = {r: 0 for r in slugs}
    for row in _respondents(f, "summary").values(r=F("current_brand__slug")).annotate(
        people=Sum("respondents")
    ):
        owners[row["r"]] = row["people"] or 0
    market = []
    for c in slugs:
        value, counts = describe(column.get(c, {}))
        market.append({"brand": c, "value": value, "n": counts.shown})
    own = {x["current"]: x["value"] for x in cells if x["current"] == x["preferred"]}
    loyalty = [{"brand": b, "value": own.get(b), "owners": owners[b]} for b in slugs]
    return {
        "brands": brands,
        "cells": cells,
        "market": market,
        "loyalty": loyalty,
        "n": sum(owners.values()),
        "source": resolved,
    }


_SWITCHING_KEYS = ("aware", "considered", "w_aware", "w_considered")


def _switching_sums(f: MetricFilters, source: Source) -> dict[tuple[str, str], dict]:
    """Raw sums per (brand driven, brand rated), from either source, in the
    shape _funnel_counts reads (awareness and consideration aren't needed
    here, so the summary doesn't keep them; they're filled with zeros).
    """
    if source == "raw":
        qs, prefix = _ratings(f, "raw")
        grouped = qs.values(
            r=F(f"{prefix}current_brand__slug"), c=F("rated_brand__slug")
        ).annotate(**_rating_totals("raw", f.weighted))
    else:
        qs = SwitchingSummary.objects.all()
        if f.wave_from:
            qs = qs.filter(wave__month__gte=f.wave_from)
        if f.wave_to:
            qs = qs.filter(wave__month__lte=f.wave_to)
        totals = {"shown": Sum("shown"), "preferred": Sum("preferred")}
        if f.weighted:
            totals |= {
                "w_shown": Sum("weighted_shown"),
                "w_shown_sq": Sum("weighted_shown_sq"),
                "w_preferred": Sum("weighted_preferred"),
            }
        grouped = qs.values(r=F("current_brand__slug"), c=F("rated_brand__slug")).annotate(
            **totals
        )
    sums = {}
    for row in grouped:
        key = (row.pop("r"), row.pop("c"))
        for name in _SWITCHING_KEYS:
            row.setdefault(name, 0)
        sums[key] = row
    return sums


def wave_bases() -> list[dict]:
    """Per survey month: sample size, ratings, and how hard weighting had to work.

    Weighting efficiency is the effective base as a share of the real one,
    (Σw)² / Σw² / n. 100% means the sample already matched the population;
    70% means weighting cost the equivalent of 30% of the interviews.
    """
    people = {
        row["wave__month"]: row
        for row in RespondentSummary.objects.values("wave__month").annotate(
            n=Sum("respondents"), w=Sum("weight_sum"), w_sq=Sum("weight_sq_sum")
        )
    }
    ratings = dict(
        RatingSummary.objects.values("wave__month")
        .annotate(shown=Sum("shown"))
        .values_list("wave__month", "shown")
    )
    rows = []
    for wave in Wave.objects.all():
        row = people.get(wave.month, {})
        n = row.get("n") or 0
        effective = effective_base(row.get("w") or 0.0, row.get("w_sq") or 0.0)
        rows.append({
            "wave": wave.label,
            "n": n,
            "ratings": ratings.get(wave.month) or 0,
            "effective_base": round(effective),
            "efficiency_pct": _pct(effective, n),
        })
    return rows


def respondents_queryset(f: MetricFilters) -> QuerySet:
    """Raw respondents behind the current filters, for the table view."""
    # select_related joins wave and brand in the same query (avoids N+1).
    return apply_filters(Respondent.objects.select_related("wave", "current_brand"), f)


ShareBy = Literal["current_brand", "fuel_type"]


def share_trend(f: MetricFilters, by: ShareBy) -> Result:
    """Each month, the share of respondents in each brand (who drives what) or fuel type.

    Read from the respondent summary, so it's fast at any size. Weighted,
    shares are of the weighted total. Each share's move since the previous
    month is tested like any other percentage (on effective bases).
    """
    if by not in ("current_brand", "fuel_type"):
        raise ValueError("by must be current_brand or fuel_type")
    key = "current_brand__slug" if by == "current_brand" else "fuel_type"
    totals = {"n": Sum("respondents"), "w": Sum("weight_sum"), "w_sq": Sum("weight_sq_sum")}
    qs = _respondents(f, "summary")
    months = {
        row["wave__month"]: row for row in qs.values("wave__month").annotate(**totals)
    }
    rows = qs.values("wave__month", key).annotate(**totals).order_by("wave__month", key)

    def counts(row: dict, month_row: dict) -> tuple[float, float]:
        """(hits, base) as effective counts, ready for proportion_z."""
        if not f.weighted:
            return row["n"] or 0, month_row["n"] or 0
        w_all = month_row["w"] or 0.0
        base = effective_base(w_all, month_row["w_sq"] or 0.0)
        return ((row["w"] or 0.0) / w_all * base if w_all else 0.0), base

    data = []
    before: dict[str, tuple[str, float, float, int]] = {}
    for row in rows:
        month_row = months[row["wave__month"]]
        wave = row["wave__month"].strftime("%Y-%m")
        hits, base = counts(row, month_row)
        point = {
            "wave": wave, "value": row[key], "share_pct": _pct(hits, base), "n": row["n"] or 0,
            "change": None, "significant": False, "vs_wave": None,
        }
        if row[key] in before:
            then_wave, then_hits, then_base, then_n = before[row[key]]
            point["change"] = round(point["share_pct"] - _pct(then_hits, then_base), 1)
            z = proportion_z(hits, base, then_hits, then_base)
            point["significant"] = is_significant(
                z, month_row["n"] or 0, then_n, f.confidence
            )
            point["vs_wave"] = then_wave
        before[row[key]] = (wave, hits, base, month_row["n"] or 0)
        data.append(point)
    return Result(data=data, n=sum(m["n"] or 0 for m in months.values()), source="summary")


def sample_balance(wave: Wave | None = None) -> dict:
    """How one month's sample compares with the UK, before and after weighting.

    For each age band, gender and region: the share of respondents, the
    weighted share and the UK target. The gap between the first and the
    last is what weighting has to fix; the weighted column shows it did.
    """
    from .weighting import TARGETS

    wave = wave or Wave.objects.order_by("-month").first()
    if wave is None:
        return {"wave": None, "rows": [], "n": 0}
    qs = RespondentSummary.objects.filter(wave=wave)
    total = qs.aggregate(n=Sum("respondents"), w=Sum("weight_sum"))
    n, w = total["n"] or 0, total["w"] or 0.0
    out = []
    for dimension, targets in TARGETS.items():
        labels = dict(DIMENSION_CHOICES[dimension].choices)
        got = {
            row[dimension]: row
            for row in qs.values(dimension).annotate(n=Sum("respondents"), w=Sum("weight_sum"))
        }
        for value, target in targets.items():
            row = got.get(value, {})
            out.append({
                "dimension": dimension, "value": value, "label": labels.get(value, value),
                "sample_pct": _pct(row.get("n") or 0, n),
                "weighted_pct": _pct(row.get("w") or 0.0, w),
                "target_pct": round(100 * target, 1),
                "n": row.get("n") or 0,
            })
    return {"wave": wave.label, "rows": out, "n": n}
