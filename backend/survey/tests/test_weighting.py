import pytest
from django.db.models import Sum

from survey.models import Respondent
from survey.weighting import MAX_WEIGHT, MIN_WEIGHT, TARGETS, effective_base, rake

pytestmark = pytest.mark.django_db


def _margins(cells, weights, index):
    totals: dict[str, float] = {}
    for cell, count in cells.items():
        totals[cell[index]] = totals.get(cell[index], 0) + count * weights[cell]
    whole = sum(totals.values())
    return {value: total / whole for value, total in totals.items()}


def test_rake_matches_every_margin():
    # A young-heavy, London-heavy sample.
    cells = {}
    for age, n_age in zip(TARGETS["age_band"], [30, 25, 15, 12, 10, 8], strict=True):
        for gender, n_gender in [("female", 1), ("male", 1), ("other", 0.05)]:
            for region in TARGETS["region"]:
                boost = 3 if region == "london" else 1
                cells[(age, gender, region)] = max(1, round(n_age * n_gender * boost))
    weights = rake(cells)
    for i, dimension in enumerate(("age_band", "gender", "region")):
        for value, share in _margins(cells, weights, i).items():
            assert share == pytest.approx(TARGETS[dimension][value], abs=0.01)


def test_rake_weights_average_one_and_are_trimmed():
    cells = {("18-24", "female", "london"): 500, ("65+", "male", "wales"): 2}
    weights = rake(cells)
    n = sum(cells.values())
    assert sum(cells[c] * w for c, w in weights.items()) == pytest.approx(n)
    # Trimmed before rescaling, so the ratio between weights stays within the caps.
    assert max(weights.values()) / min(weights.values()) <= MAX_WEIGHT / MIN_WEIGHT + 1e-9


def test_rake_empty():
    assert rake({}) == {}


def test_effective_base():
    assert effective_base(10, 10) == 10  # all weights 1: no loss
    assert effective_base(10, 20) == 5  # uneven weights: worth fewer people
    assert effective_base(0, 0) == 0


def test_seeded_sample_is_weighted_to_the_population():
    # The session seed over-samples the young; weighted, 65+ should match the target.
    everyone = Respondent.objects.aggregate(w=Sum("weight"))["w"]
    older = Respondent.objects.filter(age_band="65+").aggregate(w=Sum("weight"))["w"]
    raw_share = Respondent.objects.filter(age_band="65+").count() / Respondent.objects.count()
    assert raw_share < TARGETS["age_band"]["65+"] - 0.05
    assert older / everyone == pytest.approx(TARGETS["age_band"]["65+"], abs=0.02)
