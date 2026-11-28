import pytest

from survey.stats import is_significant, nps_z, proportion_z


def test_proportion_z_known_value():
    # 50% of 100 vs 30% of 100: pooled p = 0.4, se = sqrt(0.4*0.6*(2/100)) ≈ 0.0693
    assert proportion_z(50, 100, 30, 100) == pytest.approx(2.887, abs=0.01)


def test_proportion_z_equal_is_zero():
    assert proportion_z(40, 200, 40, 200) == 0


def test_proportion_z_empty_side_is_none():
    assert proportion_z(0, 0, 10, 100) is None


def test_proportion_z_everyone_or_no_one_is_none():
    # Both sides 100%: no variance, so no test is possible.
    assert proportion_z(10, 10, 20, 20) is None


def test_nps_z_equal_is_zero():
    assert nps_z(30, 20, 100, 60, 40, 200) == 0


def test_nps_z_direction():
    # NPS +40 vs NPS -20 on 200 people each: clearly different, positive z.
    z = nps_z(100, 20, 200, 40, 80, 200)
    assert z is not None and z > 1.96


def test_nps_z_empty_side_is_none():
    assert nps_z(0, 0, 0, 10, 5, 50) is None


@pytest.mark.parametrize(
    ("z", "n1", "n2", "expected"),
    [
        (2.5, 40, 500, False),  # low base on one side: never flagged
        (-2.0, 60, 60, True),
        (1.95, 1000, 1000, False),
        (None, 1000, 1000, False),
    ],
)
def test_is_significant(z, n1, n2, expected):
    assert is_significant(z, n1, n2) is expected


def test_confidence_levels():
    from survey.stats import is_significant, proportion_moe

    # z = 1.8 is real at 90% but not at 95% or 99%.
    assert is_significant(1.8, 100, 100, 90)
    assert not is_significant(1.8, 100, 100, 95)
    assert not is_significant(2.2, 100, 100, 99)
    assert proportion_moe(50, 100, 90) < proportion_moe(50, 100) < proportion_moe(50, 100, 99)


def test_sample_size_and_detectable_change_are_inverses():
    from survey.stats import detectable_change, sample_size_for, with_design_effect

    # The textbook case: 50% vs 55% at 95% / 80% power: (1.96 + 0.84)² · 0.5 / 0.05².
    assert sample_size_for(50, 5) == 1570
    n = sample_size_for(30, 4)
    assert abs(detectable_change(30, n) - 4) <= 0.1
    assert sample_size_for(30, 4, power=90) > n
    assert sample_size_for(30, 4, confidence=99) > n
    assert with_design_effect(1000, 80) == 1250
    assert sample_size_for(0, 4) is None and detectable_change(30, 0) is None
