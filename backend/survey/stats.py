"""Is a difference real, or just noise from who happened to answer?

Survey numbers move a little every month simply because each month asks
different people. Research tools only call a change out when it is bigger
than that noise would explain. Both tests here answer the same question,
"how many standard errors apart are these two numbers?" (the z score), and a
difference counts as real at 95% confidence when |z| is at least 1.96.

* proportion_z: for percentages such as "% who would consider Velora".
* nps_z:        for Net Promoter Scores.

A result on fewer than 50 people is never flagged, whatever z says: the
dashboard already warns that such small bases are unreliable.
"""

from __future__ import annotations

import math

LOW_BASE_THRESHOLD = 50  # below this many respondents, results are not reliable
Z_95 = 1.96  # two-sided 95% confidence
# Critical |z| for each confidence level people can choose. 95% is the
# research default; 90% flags more (and more false alarms), 99% fewer.
Z_FOR = {90: 1.645, 95: Z_95, 99: 2.576}


def proportion_z(x1: int, n1: int, x2: int, n2: int) -> float | None:
    """Two-proportion z test: x1 of n1 against x2 of n2.

    Uses the pooled proportion, the textbook version: if the two groups were
    really the same, the best guess at their shared rate is everyone combined.
    """
    if n1 == 0 or n2 == 0:
        return None
    pooled = (x1 + x2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    if se == 0:
        return None  # everyone (or no one) in both groups: nothing to test
    return (x1 / n1 - x2 / n2) / se


def _nps_variance(promoters: int, detractors: int, n: int) -> float:
    """Variance of one person's score, where promoter = +1, detractor = -1.

    NPS is the average of those scores. The variance of a score that is
    +1, 0 or -1 is E[x²] - E[x]² = (p + d) - (p - d)².
    """
    p, d = promoters / n, detractors / n
    return (p + d) - (p - d) ** 2


def nps_z(
    promoters1: int, detractors1: int, n1: int, promoters2: int, detractors2: int, n2: int
) -> float | None:
    """z score for the difference between two NPS values (on the -1..+1 scale)."""
    if n1 == 0 or n2 == 0:
        return None
    se = math.sqrt(
        _nps_variance(promoters1, detractors1, n1) / n1
        + _nps_variance(promoters2, detractors2, n2) / n2
    )
    if se == 0:
        return None
    nps1 = (promoters1 - detractors1) / n1
    nps2 = (promoters2 - detractors2) / n2
    return (nps1 - nps2) / se


def is_significant(z: float | None, n1: int, n2: int, confidence: int = 95) -> bool:
    """True when the difference is real at `confidence`% and both bases are big enough."""
    if z is None or n1 < LOW_BASE_THRESHOLD or n2 < LOW_BASE_THRESHOLD:
        return False
    return abs(z) >= Z_FOR[confidence]


# --- margins of error ---------------------------------------------------------
#
# How far the true value could plausibly be from the one measured: at 95%,
# the result ± this covers the true value 95 times out of 100. Bases here are
# effective bases, so weighting widens the margin as it should.


def proportion_moe(hits: float, base: float, confidence: int = 95) -> float | None:
    """Margin of error at `confidence`%, in percentage points, for hits out of base."""
    if base <= 0:
        return None
    p = hits / base
    # max(0, ...): with weights, rounding can push p a hair past 0 or 1.
    return round(100 * Z_FOR[confidence] * math.sqrt(max(0.0, p * (1 - p)) / base), 1)


def nps_moe(
    promoters: float, detractors: float, base: float, confidence: int = 95
) -> float | None:
    """Margin of error at `confidence`%, in NPS points (the -100..+100 scale)."""
    if base <= 0:
        return None
    # max(0, ...): when everyone is a promoter, rounding can leave -1e-17.
    variance = max(0.0, _nps_variance(promoters, detractors, base))
    return round(100 * Z_FOR[confidence] * math.sqrt(variance / base), 1)


# --- planning: sample sizes and detectable changes ------------------------------
#
# The other side of significance testing: before fieldwork, how many people
# does a survey need so that a change of a given size would be flagged?
# "Power" is the chance of flagging a change that is really there; 80% is
# the usual target. Both formulas are for two independent groups of equal
# size (this month against last, or group A against group B).

Z_POWER = {80: 0.8416, 90: 1.2816}


def detectable_change(
    p_pct: float, n: float, confidence: int = 95, power: int = 80
) -> float | None:
    """Smallest change, in percentage points, that `n` people per group would
    flag with the given power, around a level of p_pct%."""
    if n <= 0 or not 0 < p_pct < 100:
        return None
    p = p_pct / 100
    return round(100 * (Z_FOR[confidence] + Z_POWER[power]) * math.sqrt(2 * p * (1 - p) / n), 1)


def sample_size_for(
    p_pct: float, change_pts: float, confidence: int = 95, power: int = 80
) -> int | None:
    """People needed per group to flag a change of change_pts around p_pct%.

    The inverse of detectable_change, rounded up: n = (zα + zβ)² · 2p(1−p) / d².
    """
    if change_pts <= 0 or not 0 < p_pct < 100:
        return None
    p, d = p_pct / 100, change_pts / 100
    return math.ceil((Z_FOR[confidence] + Z_POWER[power]) ** 2 * 2 * p * (1 - p) / d**2)


def with_design_effect(n: int, efficiency_pct: float) -> int:
    """Interviews needed once weighting costs some precision.

    Weighting efficiency is effective base / real base (see the data
    dictionary), so a survey weighted at 80% efficiency needs n / 0.8
    interviews to keep the same precision.
    """
    if efficiency_pct <= 0:
        return n
    return math.ceil(n * 100 / min(efficiency_pct, 100))
