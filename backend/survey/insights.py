"""Findings in plain English: what a researcher would point out first.

Three kinds, each one already tested for significance at 95%, so this page
never "finds" noise:

* change:  a brand's consideration or NPS moved since the previous month;
* trend:   it moved between the first and last three months of the range;
* segment: the group (an age band, a region...) where a brand is considered
           most, against everyone else shown it.

Built from the same metrics as the dashboards, so every sentence matches a
chart. Each finding names its brand, so the page can link to it.
"""

from __future__ import annotations

import dataclasses

from django.db.models import F

from . import metrics
from .metrics import DIMENSION_CHOICES, MetricFilters
from .models import Brand, Wave
from .stats import is_significant, proportion_z

DIMENSION_WORDS = {"age_band": "age", "gender": "gender", "region": "region", "fuel_type": "fuel"}
SEGMENTS_PER_BRAND = 1  # the strongest one; more reads like a table, not a finding


def insights(f: MetricFilters, source: metrics.RequestedSource = "auto") -> dict:
    names = dict(Brand.objects.values_list("slug", "name"))
    items = [*_changes(f, names, source), *_trends(f, names, source), *_segments(f, names, source)]
    waves = _waves_in_range(f)
    return {
        "latest": waves[-1].label if waves else None,
        "items": items,
        "n": metrics.base_size(f, source).n,
        "source": metrics.resolve_source(source, f, uses_ratings=True),
    }


def _waves_in_range(f: MetricFilters) -> list[Wave]:
    waves = Wave.objects.all()
    if f.wave_from:
        waves = waves.filter(month__gte=f.wave_from)
    if f.wave_to:
        waves = waves.filter(month__lte=f.wave_to)
    return list(waves)


def _item(kind: str, brand: str, name: str, text: str, size: float, **extra) -> dict:
    return {"kind": kind, "brand": brand, "name": name, "text": text, "size": abs(size), **extra}


def _moves(rows: list[dict], names: dict, kind: str, when: str) -> list[dict]:
    """Sentences for the significant differences in a `compare` result (a = later)."""
    found = []
    for row in rows:
        brand, name = row["brand"], names[row["brand"]]
        if row["consider_significant"]:
            diff = row["consider_diff"]
            found.append(_item(
                kind, brand, name,
                f"{name}'s consideration {'rose' if diff > 0 else 'fell'} {abs(diff)} points"
                f" {when}, from {row['b']['considered_pct']}% to {row['a']['considered_pct']}%.",
                diff, metric="consideration", direction="up" if diff > 0 else "down",
            ))
        if row["nps_significant"] and row["nps_diff"] is not None:
            diff = row["nps_diff"]
            found.append(_item(
                kind, brand, name,
                f"{name}'s NPS {'rose' if diff > 0 else 'fell'} {abs(diff)} points {when},"
                f" from {row['b']['nps']} to {row['a']['nps']}.",
                diff, metric="nps", direction="up" if diff > 0 else "down",
            ))
    return sorted(found, key=lambda item: -item["size"])


def _changes(f: MetricFilters, names: dict, source) -> list[dict]:
    result = metrics.movers(f, source)
    if not result["latest"]:
        return []
    when = f"in {result['latest']} (vs {result['previous']})"
    return _moves(result["data"], names, "change", when)


def _trends(f: MetricFilters, names: dict, source) -> list[dict]:
    """First three months of the range against the last three."""
    waves = _waves_in_range(f)
    if len(waves) < 6:
        return []  # the two ends would overlap
    first = dataclasses.replace(f, wave_from=waves[0].month, wave_to=waves[2].month)
    last = dataclasses.replace(f, wave_from=waves[-3].month, wave_to=waves[-1].month)
    when = f"between {waves[0].label}–{waves[2].label} and {waves[-3].label}–{waves[-1].label}"
    return _moves(metrics.compare(last, first, source)["data"], names, "trend", when)


def _segments(f: MetricFilters, names: dict, source) -> list[dict]:
    """Per brand, the segment that considers it most, if significantly above the rest.

    One grouped query per profile question covers every brand at once.
    """
    resolved = metrics.resolve_source(source, f, uses_ratings=True)
    best: dict[str, list[dict]] = {}
    for dimension, choices in DIMENSION_CHOICES.items():
        labels = dict(choices.choices)
        qs, prefix = metrics._ratings(f, resolved)
        grouped = qs.values(b=F("rated_brand__slug"), s=F(f"{prefix}{dimension}")).annotate(
            **metrics._rating_totals(resolved, f.weighted)
        )
        by_brand: dict[str, dict[str, dict]] = {}
        for row in grouped:
            brand, segment = row.pop("b"), row.pop("s")
            by_brand.setdefault(brand, {})[segment] = row
        for brand, segments in by_brand.items():
            total: dict = {}
            for raw in segments.values():
                total = metrics._add(total, raw)
            for segment, raw in segments.items():
                here = metrics._funnel_counts(raw, f.weighted)
                rest = metrics._funnel_counts(metrics._add(total, raw, -1), f.weighted)
                if not here.base or not rest.base:
                    continue
                z = proportion_z(here.considered, here.base, rest.considered, rest.base)
                if z is None or z <= 0 or not is_significant(
                    z, here.shown, rest.shown, f.confidence
                ):
                    continue
                pct, rest_pct = metrics._pct(here.considered, here.base), metrics._pct(
                    rest.considered, rest.base
                )
                name = names[brand]
                best.setdefault(brand, []).append(_item(
                    "segment", brand, name,
                    f"{name} is considered most by {labels[segment]}"
                    f" ({DIMENSION_WORDS[dimension]}):"
                    f" {pct}%, against {rest_pct}% of everyone else shown it.",
                    pct - rest_pct, dimension=dimension, segment=segment,
                ))
    found = []
    for items in best.values():
        found += sorted(items, key=lambda item: -item["size"])[:SEGMENTS_PER_BRAND]
    return sorted(found, key=lambda item: -item["size"])
