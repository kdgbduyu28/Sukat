import dataclasses
from datetime import date

import pytest

from survey.metrics import (
    MetricFilters,
    SourceUnavailable,
    base_size,
    brand_nps,
    breakdown,
    compare,
    crosstab,
    driver_profile,
    funnel,
    funnel_trend,
    movers,
    nps_score,
    nps_trend,
    owner_stats,
    resolve_source,
)
from survey.tests.conftest import SESSION_RESPONDENTS

pytestmark = pytest.mark.django_db

# Filter sets that both raw and summary tables can answer.
SHARED_FILTERS = [
    MetricFilters(),
    MetricFilters(wave_from=date(2025, 6, 1), wave_to=date(2026, 3, 1)),
    MetricFilters(age_bands=("18-24", "25-34"), regions=("london",)),
    MetricFilters(fuel_types=("electric",)),
    MetricFilters(genders=("female",), wave_from=date(2026, 1, 1)),
]
# Respondent-based metrics can also filter by the brand people drive.
RESPONDENT_FILTERS = [*SHARED_FILTERS, MetricFilters(current_brands=("arden", "velora"))]


@pytest.mark.parametrize("f", RESPONDENT_FILTERS)
def test_nps_trend_raw_equals_summary(f):
    raw, summary = nps_trend(f, source="raw"), nps_trend(f, source="summary")
    assert (raw.source, summary.source) == ("raw", "summary")
    assert raw.data == summary.data
    assert raw.n == summary.n


@pytest.mark.parametrize("f", SHARED_FILTERS)
def test_funnel_raw_equals_summary(f):
    raw, summary = funnel(f, source="raw"), funnel(f, source="summary")
    assert raw.data == summary.data
    assert raw.n == summary.n


@pytest.mark.parametrize("f", RESPONDENT_FILTERS)
def test_breakdown_nps_raw_equals_summary(f):
    raw = breakdown(f, metric="nps", by="region", source="raw")
    summary = breakdown(f, metric="nps", by="region", source="summary")
    assert raw.data == summary.data


@pytest.mark.parametrize("f", SHARED_FILTERS)
def test_breakdown_consideration_raw_equals_summary(f):
    kwargs = {"metric": "consideration", "by": "age_band", "brand": "velora"}
    raw = breakdown(f, source="raw", **kwargs)
    summary = breakdown(f, source="summary", **kwargs)
    assert raw.data == summary.data


def test_auto_prefers_summary():
    assert funnel(MetricFilters()).source == "summary"
    assert nps_trend(MetricFilters(current_brands=("velora",))).source == "summary"


def test_current_brand_forces_raw_for_funnel():
    f = MetricFilters(current_brands=("velora",))
    assert funnel(f).source == "raw"
    with pytest.raises(SourceUnavailable):
        funnel(f, source="summary")


def test_resolve_source_rules():
    plain, owners = MetricFilters(), MetricFilters(current_brands=("velora",))
    assert resolve_source("auto", plain, uses_ratings=True) == "summary"
    assert resolve_source("raw", plain, uses_ratings=False) == "raw"
    assert resolve_source("auto", owners, uses_ratings=False) == "summary"
    assert resolve_source("auto", owners, uses_ratings=True) == "raw"


def test_base_size_counts_respondents():
    assert base_size(MetricFilters()).n == SESSION_RESPONDENTS
    assert base_size(MetricFilters(), source="raw").n == SESSION_RESPONDENTS


def test_nps_trend_defaults_to_top_five_brands():
    brands = {row["brand"] for row in nps_trend(MetricFilters()).data}
    assert len(brands) == 5


def test_funnel_shape():
    result = funnel(MetricFilters())
    assert result.n == SESSION_RESPONDENTS
    first = result.data[0]
    assert set(first) == {
        "brand", "name", "shown", "considered", "shown_base",
        "aware_pct", "considered_pct", "considered_moe", "preferred_pct",
    }
    considered = [row["considered_pct"] for row in result.data]
    assert considered == sorted(considered, reverse=True)


def test_breakdown_lists_every_segment_in_order():
    result = breakdown(MetricFilters(), metric="nps", by="age_band")
    assert [row["segment"] for row in result.data] == [
        "18-24", "25-34", "35-44", "45-54", "55-64", "65+",
    ]
    assert result.n == SESSION_RESPONDENTS


def test_empty_filters_no_crash():
    nobody = MetricFilters(wave_from=date(2030, 1, 1))
    assert nps_trend(nobody).data == []
    assert nps_trend(nobody).n == 0
    assert funnel(nobody).data == []
    assert funnel(nobody).n == 0
    segments = breakdown(nobody, metric="nps", by="gender").data
    assert all(row["n"] == 0 and row["value"] is None and row["low_base"] for row in segments)
    assert base_size(nobody).n == 0


def test_nps_formula():
    # 1 promoter, 1 passive, 1 detractor: 33.3% - 33.3% = 0.
    assert nps_score(promoters=1, detractors=1, n=3) == 0.0
    assert nps_score(promoters=2, detractors=0, n=4) == 50.0
    assert nps_score(promoters=0, detractors=3, n=3) == -100.0
    assert nps_score(promoters=0, detractors=0, n=0) is None


def test_consideration_requires_brand():
    with pytest.raises(ValueError):
        breakdown(MetricFilters(), metric="consideration", by="region")


def test_nps_trend_points_carry_low_base():
    # One wave x one brand x a narrow filter rests on few people (finding #4).
    narrow = MetricFilters(age_bands=("18-24",), regions=("north_east",))
    rows = nps_trend(narrow).data
    assert rows and all("low_base" in row for row in rows)
    assert all(row["low_base"] == (row["n"] < 50) for row in rows)


def test_nps_breakdown_brand_respects_current_brand_filter():
    # Asking for Velora drivers among people who drive Arden is nobody (finding #5).
    f = MetricFilters(current_brands=("arden",))
    result = breakdown(f, metric="nps", by="region", brand="velora")
    assert result.n == 0
    assert all(row["value"] is None and row["low_base"] for row in result.data)
    both = MetricFilters(current_brands=("arden", "velora"))
    only_velora = MetricFilters(current_brands=("velora",))
    assert (
        breakdown(both, metric="nps", by="region", brand="velora").data
        == breakdown(only_velora, metric="nps", by="region").data
    )


# --- v2: significance, brand pages, compare -----------------------------------


def test_nps_trend_change_vs_previous_wave():
    rows = [r for r in nps_trend(MetricFilters(), brands=("arden",)).data]
    assert rows[0]["change"] is None and rows[0]["vs_wave"] is None
    assert not rows[0]["significant"]
    for before, now in zip(rows, rows[1:], strict=False):
        assert now["vs_wave"] == before["wave"]
        assert now["change"] == pytest.approx(now["nps"] - before["nps"], abs=0.11)


def test_nps_trend_change_skips_empty_waves():
    # Only every other month in the data: each point compares with the last one present.
    f = MetricFilters(age_bands=("18-24",), regions=("northern_ireland",), genders=("other",))
    rows = nps_trend(f, brands=("arden", "velora", "calder")).data
    by_brand: dict[str, list] = {}
    for row in rows:
        by_brand.setdefault(row["brand"], []).append(row)
    for series in by_brand.values():
        for before, now in zip(series, series[1:], strict=False):
            assert now["vs_wave"] == before["wave"]
    # Tiny bases are never flagged.
    assert not any(row["significant"] for row in rows)


@pytest.mark.parametrize("f", RESPONDENT_FILTERS)
def test_brand_nps_raw_equals_summary(f):
    assert brand_nps(f, source="raw").data == brand_nps(f, source="summary").data


def test_brand_nps_covers_everyone():
    result = brand_nps(MetricFilters())
    assert result.n == SESSION_RESPONDENTS
    sizes = [row["n"] for row in result.data]
    assert sizes == sorted(sizes, reverse=True)


@pytest.mark.parametrize("f", SHARED_FILTERS)
def test_funnel_trend_raw_equals_summary(f):
    raw = funnel_trend(f, "velora", source="raw")
    summary = funnel_trend(f, "velora", source="summary")
    assert raw.data == summary.data
    assert raw.n == summary.n


def test_funnel_trend_one_point_per_wave():
    rows = funnel_trend(MetricFilters(), "velora").data
    assert len(rows) == 24
    assert rows[0]["change"] is None


@pytest.mark.parametrize("f", RESPONDENT_FILTERS)
def test_driver_profile_raw_equals_summary(f):
    assert (
        driver_profile(f, "arden", source="raw").data
        == driver_profile(f, "arden", source="summary").data
    )


def test_driver_profile_shares_add_up():
    result = driver_profile(MetricFilters(), "arden")
    for dimension in ("age_band", "gender", "region", "fuel_type"):
        rows = [r for r in result.data if r["dimension"] == dimension]
        assert sum(r["drivers_pct"] for r in rows) == pytest.approx(100, abs=0.5)
        assert sum(r["market_pct"] for r in rows) == pytest.approx(100, abs=0.5)


def test_driver_profile_other_brand_filter_is_nobody():
    result = driver_profile(MetricFilters(current_brands=("velora",)), "arden")
    assert result.n == 0
    assert all(row["drivers_pct"] == 0 for row in result.data)


def test_compare_identical_groups_flags_nothing():
    result = compare(MetricFilters(), MetricFilters())
    assert len(result["data"]) == 20
    rows = result["data"]
    assert all(row["consider_diff"] == 0 and not row["consider_significant"] for row in rows)
    assert all(not row["nps_significant"] for row in result["data"])


def test_compare_young_vs_old():
    young, old = MetricFilters(age_bands=("18-24",)), MetricFilters(age_bands=("65+",))
    result = compare(young, old)
    assert len(result["data"]) == 20
    assert result["a"].n + result["b"].n < SESSION_RESPONDENTS
    row = result["data"][0]
    assert row["consider_diff"] == pytest.approx(
        row["a"]["considered_pct"] - row["b"]["considered_pct"], abs=0.11
    )


# --- weighting -------------------------------------------------------------------


def _close(a, b):
    """Raw and summary sum floats in a different order; compare to 0.05."""
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_close(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and abs(a - b) <= 0.05
    return a == b


WEIGHTED = [dataclasses.replace(f, weighted=True) for f in SHARED_FILTERS]


@pytest.mark.parametrize("f", WEIGHTED)
def test_weighted_raw_equals_summary(f):
    assert _close(funnel(f, source="raw").data, funnel(f, source="summary").data)
    assert _close(nps_trend(f, source="raw").data, nps_trend(f, source="summary").data)
    assert _close(brand_nps(f, source="raw").data, brand_nps(f, source="summary").data)
    assert _close(
        driver_profile(f, "arden", source="raw").data,
        driver_profile(f, "arden", source="summary").data,
    )


def test_weighting_keeps_real_base_but_shrinks_effective_base():
    plain, weighted = brand_nps(MetricFilters()), brand_nps(MetricFilters(weighted=True))
    assert plain.n == weighted.n
    for p, w in zip(plain.data, weighted.data, strict=True):
        assert p["n"] == w["n"]
        assert w["base"] <= p["base"] + 1e-6


# --- owners, crosstab, movers ------------------------------------------------


@pytest.mark.parametrize("f", RESPONDENT_FILTERS)
def test_owner_stats_raw_equals_summary(f):
    assert (
        owner_stats(f, "arden", source="raw").data
        == owner_stats(f, "arden", source="summary").data
    )


def test_owner_stats_shape():
    drivers, market = owner_stats(MetricFilters(), "arden").data
    assert (drivers["group"], market["group"]) == ("drivers", "market")
    assert market["n"] == SESSION_RESPONDENTS
    total = drivers["promoters_pct"] + drivers["passives_pct"] + drivers["detractors_pct"]
    assert total == pytest.approx(100, abs=0.2)
    assert 1 <= drivers["satisfaction"] <= 5


def test_owner_stats_other_brand_filter_is_nobody():
    drivers, _ = owner_stats(MetricFilters(current_brands=("velora",)), "arden").data
    assert drivers["n"] == 0 and drivers["nps"] is None


@pytest.mark.parametrize("f", SHARED_FILTERS)
def test_crosstab_raw_equals_summary(f):
    kwargs = {"rows": "age_band", "cols": "fuel_type", "metric": "consideration", "brand": "velora"}
    raw, summary = crosstab(f, source="raw", **kwargs), crosstab(f, source="summary", **kwargs)
    raw.pop("source")
    summary.pop("source")
    assert raw == summary


def test_crosstab_totals_add_up():
    table = crosstab(MetricFilters(), "gender", "region", "nps")
    assert len(table["cells"]) == 3 * 12
    assert table["total"]["n"] == SESSION_RESPONDENTS
    assert sum(row["n"] for row in table["row_totals"]) == SESSION_RESPONDENTS
    assert sum(col["n"] for col in table["col_totals"]) == SESSION_RESPONDENTS
    assert all(cell["sig"] in (None, "higher", "lower") for cell in table["cells"])


def test_crosstab_rejects_same_dimension_and_missing_brand():
    with pytest.raises(ValueError):
        crosstab(MetricFilters(), "region", "region", "nps")
    with pytest.raises(ValueError):
        crosstab(MetricFilters(), "region", "gender", "consideration")


def test_movers_compares_the_last_two_months():
    result = movers(MetricFilters())
    assert (result["latest"], result["previous"]) == ("2026-11", "2026-10")
    assert len(result["data"]) == 20
    flagged = [r["consider_significant"] or r["nps_significant"] for r in result["data"]]
    assert flagged == sorted(flagged, reverse=True)  # real changes first


def test_movers_respects_wave_to():
    result = movers(MetricFilters(wave_to=date(2025, 12, 1)))
    assert (result["latest"], result["previous"]) == ("2025-12", "2025-11")


def test_switching_matrix():
    from survey.metrics import switching, wave_bases

    table = switching(MetricFilters(current_brands=("velora",)))  # current brand is ignored
    brands = [b["slug"] for b in table["brands"]]
    assert len(table["cells"]) == len(brands) ** 2
    assert table["n"] == SESSION_RESPONDENTS
    assert sum(row["owners"] for row in table["loyalty"]) == SESSION_RESPONDENTS
    # Owners prefer their own brand far more often than others do (the seed's loyalty).
    diagonal = [c for c in table["cells"] if c["current"] == c["preferred"]]
    assert sum(c["sig"] == "higher" for c in diagonal) > len(diagonal) / 2
    assert all(c["sig"] in (None, "higher", "lower") for c in table["cells"])

    months = wave_bases()
    assert sum(m["n"] for m in months) == SESSION_RESPONDENTS
    assert all(0 < m["efficiency_pct"] <= 100 for m in months if m["n"])


def test_rolling_three_month_windows():
    monthly = funnel_trend(MetricFilters(), "velora").data
    pooled = funnel_trend(MetricFilters(rolling=3), "velora").data
    assert len(pooled) == len(monthly) - 2
    first = pooled[0]
    assert (first["window_start"], first["wave"]) == (monthly[0]["wave"], monthly[2]["wave"])
    assert first["shown"] == sum(m["shown"] for m in monthly[:3])
    # A window is the same as asking for those three months in one go.
    span = MetricFilters(wave_from=_month(monthly[0]["wave"]), wave_to=_month(monthly[2]["wave"]))
    velora = next(r for r in funnel(span).data if r["brand"] == "velora")
    assert first["considered_pct"] == velora["considered_pct"]
    # Changes compare with the window three months back, never an overlapping one.
    assert first["vs_wave"] is None
    assert pooled[3]["vs_wave"] == pooled[0]["wave"]


def test_rolling_nps_raw_equals_summary_and_counts_people_once():
    f = MetricFilters(rolling=3)
    raw, summary = nps_trend(f, ("velora",), "raw"), nps_trend(f, ("velora",), "summary")
    points = [(p["wave"], p["nps"], p["moe"]) for p in raw.data]
    assert points == [(p["wave"], p["nps"], p["moe"]) for p in summary.data]
    monthly = nps_trend(MetricFilters(), ("velora",))
    assert raw.n == monthly.n


def _month(label: str) -> date:
    return date(int(label[:4]), int(label[5:]), 1)


def test_margins_of_error():
    from survey.stats import nps_moe, proportion_moe

    assert proportion_moe(50, 100) == 9.8  # the classic ±10 points on 100 people
    assert proportion_moe(500, 1000) == 3.1
    assert proportion_moe(0, 0) is None
    assert nps_moe(30, 30, 100) == round(100 * 1.96 * (0.6 / 100) ** 0.5, 1)
    row = funnel(MetricFilters()).data[0]
    assert 0 < row["considered_moe"] < 10
    # Weighting shrinks the effective base, so the margin can only widen.
    weighted_rows = funnel(MetricFilters(weighted=True)).data
    weighted = next(r for r in weighted_rows if r["brand"] == row["brand"])
    assert weighted["considered_moe"] >= row["considered_moe"] - 0.1


def test_insights_are_all_significant_findings():
    from survey.insights import insights

    result = insights(MetricFilters())
    assert result["latest"] == "2026-11"
    kinds = {item["kind"] for item in result["items"]}
    assert kinds <= {"change", "trend", "segment"}
    # The seed halves one brand's consideration partway through, so the
    # first-three against last-three months comparison must find it.
    assert any(i["kind"] == "trend" and i["brand"] == "velora" and i["direction"] == "down"
               for i in result["items"])
    segments = [i for i in result["items"] if i["kind"] == "segment"]
    assert len({i["brand"] for i in segments}) == len(segments)  # one per brand
    assert all(i["size"] > 0 for i in result["items"])


def test_fuel_mix_over_time_shows_the_ev_rise():
    from survey.metrics import share_trend

    result = share_trend(MetricFilters(), "fuel_type")
    assert result.n == SESSION_RESPONDENTS
    by_wave: dict[str, float] = {}
    for row in result.data:
        by_wave[row["wave"]] = by_wave.get(row["wave"], 0) + row["share_pct"]
    assert all(abs(total - 100) < 0.5 for total in by_wave.values())
    ev = [row for row in result.data if row["value"] == "electric"]
    first = sum(r["share_pct"] for r in ev[:6]) / 6
    last = sum(r["share_pct"] for r in ev[-6:]) / 6
    assert last > first + 8  # the seed's 5% → 25%
    with pytest.raises(ValueError):
        share_trend(MetricFilters(), "region")


def test_weighting_moves_the_sample_to_the_targets():
    from survey.metrics import sample_balance

    balance = sample_balance()
    assert balance["wave"] == "2026-11"
    ages = [r for r in balance["rows"] if r["dimension"] == "age_band"]
    raw_gap = sum(abs(r["sample_pct"] - r["target_pct"]) for r in ages)
    weighted_gap = sum(abs(r["weighted_pct"] - r["target_pct"]) for r in ages)
    assert weighted_gap < raw_gap / 2


@pytest.mark.parametrize("weighted", [False, True])
def test_switching_summary_equals_raw(weighted):
    from survey.metrics import switching

    f = MetricFilters(wave_from=date(2025, 6, 1), weighted=weighted)
    raw, summary = switching(f, "raw"), switching(f, "summary")
    assert (raw.pop("source"), summary.pop("source")) == ("raw", "summary")
    assert _close(raw, summary)


def test_switching_with_profile_filters_reads_raw():
    from survey.metrics import switching

    assert switching(MetricFilters(regions=("london",)))["source"] == "raw"
    assert switching(MetricFilters())["source"] == "summary"
    with pytest.raises(SourceUnavailable):
        switching(MetricFilters(regions=("london",)), "summary")


def test_a_stricter_confidence_level_flags_fewer_changes():
    def count_flags(level: int) -> int:
        rows = funnel_trend(MetricFilters(confidence=level), "velora").data
        return sum(r["significant"] for r in rows)

    flagged = {level: count_flags(level) for level in (90, 95, 99)}
    assert flagged[90] >= flagged[95] >= flagged[99]
