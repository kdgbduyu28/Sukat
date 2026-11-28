"""Survey weighting: make the sample look like the UK.

Online panels never match the population exactly; this one has too many
young people and too few over-65s. Weighting fixes that by counting each
respondent as more or less than one person, so that weighted totals match
known population shares (the "targets").

Method: rim weighting ("raking"), the standard in market research. Adjust
the weights so the age mix matches, then gender, then region, and repeat.
Each pass slightly upsets the previous one, but the adjustments shrink
quickly and after a few rounds all three match at once.

Everyone with the same wave, age band, gender and region gets the same
weight, so the raking runs on at most 216 cells per wave in Python, and one
UPDATE ... FROM writes the result to every respondent.
"""

from __future__ import annotations

from collections import defaultdict

from django.db import connection, transaction

Cell = tuple[str, str, str]  # (age_band, gender, region)
DIMENSIONS = ("age_band", "gender", "region")

# Approximate UK adult population shares (ONS mid-year estimates, rounded).
TARGETS: dict[str, dict[str, float]] = {
    "age_band": {
        "18-24": 0.11, "25-34": 0.17, "35-44": 0.16, "45-54": 0.17, "55-64": 0.16, "65+": 0.23,
    },
    "gender": {"female": 0.505, "male": 0.485, "other": 0.01},
    "region": {
        "north_east": 0.04, "north_west": 0.11, "yorkshire": 0.08, "east_midlands": 0.07,
        "west_midlands": 0.09, "east_of_england": 0.095, "london": 0.135, "south_east": 0.14,
        "south_west": 0.085, "wales": 0.045, "scotland": 0.08, "northern_ireland": 0.03,
    },
}

# Weights outside this range make results swing on a handful of people, so
# they're capped ("trimmed"), a usual compromise between accuracy and noise.
MIN_WEIGHT, MAX_WEIGHT = 0.2, 5.0


def rake(
    cells: dict[Cell, int],
    targets: dict[str, dict[str, float]] = TARGETS,
    iterations: int = 50,
    tolerance: float = 1e-6,
) -> dict[Cell, float]:
    """A weight for each cell so the weighted margins match the targets.

    `cells` maps (age_band, gender, region) to how many respondents are in
    it. Weights average 1 across respondents, so weighted totals stay on the
    same scale as head counts.
    """
    n = sum(cells.values())
    if n == 0:
        return {}
    weights = {cell: 1.0 for cell in cells}
    for _ in range(iterations):
        biggest_change = 0.0
        for i, dimension in enumerate(DIMENSIONS):
            weighted = defaultdict(float)  # current weighted total per value
            for cell, count in cells.items():
                weighted[cell[i]] += count * weights[cell]
            for cell in cells:
                have = weighted[cell[i]]
                want = targets[dimension].get(cell[i], 0) * n
                if have > 0 and want > 0:
                    factor = want / have
                    weights[cell] *= factor
                    biggest_change = max(biggest_change, abs(factor - 1))
        if biggest_change < tolerance:
            break

    # Trim, then rescale so the weights still average 1.
    trimmed = {cell: min(MAX_WEIGHT, max(MIN_WEIGHT, w)) for cell, w in weights.items()}
    total = sum(count * trimmed[cell] for cell, count in cells.items())
    return {cell: w * n / total for cell, w in trimmed.items()}


def effective_base(weight_sum: float, weight_sq_sum: float) -> float:
    """Kish's effective sample size: (Σw)² / Σw².

    Uneven weights make results noisier, as if fewer people had answered.
    Significance tests on weighted numbers use this smaller base.
    """
    return weight_sum * weight_sum / weight_sq_sum if weight_sq_sum else 0.0


@transaction.atomic
def apply_weights(wave_ids: list[int] | None = None) -> int:
    """Rake each wave (or just `wave_ids`) and store the weights. Returns cells written."""
    where = "WHERE wave_id = ANY(%s)" if wave_ids else ""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT wave_id, age_band, gender, region, COUNT(*) FROM survey_respondent"
            f" {where} GROUP BY 1, 2, 3, 4",
            [wave_ids] if wave_ids else [],
        )
        by_wave: dict[int, dict[Cell, int]] = defaultdict(dict)
        for wave_id, age, gender, region, count in cur.fetchall():
            by_wave[wave_id][(age, gender, region)] = count

        rows = [
            (wave_id, *cell, weight)
            for wave_id, cells in by_wave.items()
            for cell, weight in rake(cells).items()
        ]
        # Dropped at commit, but a second run in the same transaction (the
        # seed then an import, in tests) would still find it.
        cur.execute("DROP TABLE IF EXISTS cell_weight")
        cur.execute(
            "CREATE TEMP TABLE cell_weight"
            " (wave_id int, age_band text, gender text, region text, weight float8)"
            " ON COMMIT DROP"
        )
        cur.executemany("INSERT INTO cell_weight VALUES (%s, %s, %s, %s, %s)", rows)
        cur.execute(
            "UPDATE survey_respondent r SET weight = c.weight FROM cell_weight c"
            " WHERE r.wave_id = c.wave_id AND r.age_band = c.age_band"
            " AND r.gender = c.gender AND r.region = c.region"
        )
    return len(rows)
