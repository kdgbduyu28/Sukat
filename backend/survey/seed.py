"""Generate a made-up UK car-buyer survey.

Nothing here is real: brands are invented and every respondent is random.
The data has a few deliberate trends so the dashboard tells a story:

* Electric-car ownership rises from about 5% to about 25% over the two years.
* Velora's consideration roughly halves from the 2025-12 wave onward.
* Each brand has its own typical NPS, so brands differ visibly.
* A quarter of people explain their score in words (comments.py).
* Brands appeal to different people (see _AFFINITY): Lumen to EV drivers and
  the young, Calder to Scotland and older buyers, and so on. That shapes both
  who owns each brand and who would consider it, so brand pages and
  comparisons show real differences between groups.

Speed: a million respondents means ~10 million ratings. Inserting those one
`INSERT` at a time would take ages, so rows are streamed into Postgres with
`COPY ... FROM STDIN`, the bulk-load path, in batches of tab-separated text.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from datetime import date

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from rest_framework.authtoken.models import Token

from .choices import AgeBand, FuelType, Gender, IntentWindow, Region
from .comments import code_comment, generate_comment
from .summaries import rebuild_summaries
from .weighting import apply_weights

# (slug, name, market weight, NPS mean, awareness, consideration-if-aware)
_BRAND_PROFILES = [
    ("arden", "Arden", 9, 7.4, 0.92, 0.45),
    ("brisa", "Brisa", 7, 6.8, 0.88, 0.40),
    ("calder", "Calder", 8, 7.9, 0.90, 0.50),
    ("dovan", "Dovan", 6, 6.2, 0.80, 0.30),
    ("elvane", "Elvane", 4, 8.4, 0.65, 0.42),
    ("fenmore", "Fenmore", 5, 6.9, 0.75, 0.33),
    ("galvin", "Galvin", 7, 7.1, 0.86, 0.38),
    ("harlow", "Harlow", 3, 5.8, 0.60, 0.22),
    ("isara", "Isara", 6, 7.6, 0.82, 0.44),
    ("juno", "Juno", 4, 8.1, 0.58, 0.40),
    ("kestra", "Kestra", 5, 6.5, 0.72, 0.30),
    ("lumen", "Lumen", 3, 8.6, 0.55, 0.48),
    ("marlo", "Marlo", 6, 7.0, 0.84, 0.36),
    ("norvik", "Norvik", 4, 7.3, 0.66, 0.34),
    ("orsa", "Orsa", 5, 6.4, 0.78, 0.28),
    ("pellam", "Pellam", 2, 5.5, 0.45, 0.20),
    ("quill", "Quill", 3, 7.7, 0.50, 0.37),
    ("rovan", "Rovan", 6, 6.7, 0.83, 0.35),
    ("solent", "Solent", 4, 7.2, 0.70, 0.39),
    ("velora", "Velora", 7, 7.5, 0.87, 0.46),
]
BRANDS: list[tuple[str, str]] = [(slug, name) for slug, name, *_ in _BRAND_PROFILES]

# Who each brand appeals to: profile value → multiplier on how likely such a
# person is to own the brand and to consider it. Values not listed are 1.0.
_AFFINITY: dict[str, dict[str, float]] = {
    "lumen": {"electric": 4.0, "18-24": 1.5, "25-34": 1.5, "london": 1.5},
    "elvane": {"electric": 3.0, "plugin_hybrid": 2.0},
    "juno": {"electric": 2.5, "25-34": 1.4},
    "calder": {"scotland": 2.5, "northern_ireland": 1.5, "55-64": 1.3, "65+": 1.4},
    "arden": {"55-64": 1.4, "65+": 1.6, "diesel": 1.4},
    "brisa": {"18-24": 1.8, "25-34": 1.5, "female": 1.2},
    "kestra": {"18-24": 1.6, "hybrid": 1.4},
    "pellam": {"65+": 1.8, "wales": 1.8},
    "dovan": {"diesel": 1.8, "north_east": 1.5, "yorkshire": 1.4},
    "rovan": {"london": 1.8, "south_east": 1.4},
    "harlow": {"northern_ireland": 2.0},
    "quill": {"female": 1.4, "hybrid": 1.5},
}


def _appeal(slug: str, profile: tuple[str, ...]) -> float:
    """How strongly a brand appeals to someone with this profile (1.0 = average)."""
    appeal = 1.0
    for value in profile:
        appeal *= _AFFINITY.get(slug, {}).get(value, 1.0)
    return appeal

# 24 monthly waves: 2024-12 … 2026-11.
WAVES: list[date] = [date(2024 + (11 + i) // 12, (11 + i) % 12 + 1, 1) for i in range(24)]

VELORA_DROP_FROM = date(2025, 12, 1)
DEMO_USERNAME = "demo"
DEMO_PASSWORD = "sukat-demo"
BATCH = 50_000  # respondents per COPY batch (keeps memory flat)

_AGE = [c.value for c in AgeBand]
# Like most online panels, the sample has too many young people and too few
# over-65s; weighting.py corrects that.
_AGE_WEIGHTS = [16, 22, 19, 17, 14, 12]
_AGE_SAT_BONUS = dict(zip(_AGE, [-0.3, -0.2, 0.0, 0.1, 0.2, 0.3], strict=True))
_GENDER = [c.value for c in Gender]
_GENDER_WEIGHTS = [49, 49, 2]
_REGION = [c.value for c in Region]
# Roughly in line with UK regional population sizes.
_REGION_WEIGHTS = [4, 11, 8, 7, 9, 9, 13, 14, 8, 5, 8, 3]
_NON_EV_FUELS = [FuelType.PETROL, FuelType.DIESEL, FuelType.HYBRID, FuelType.PLUGIN_HYBRID]
_NON_EV_WEIGHTS = [50, 20, 20, 10]
_INTENT = [c.value for c in IntentWindow]
_INTENT_WEIGHTS = [15, 20, 40, 25]


def _clamp(value: float, low: int, high: int) -> int:
    return max(low, min(high, round(value)))


def _say(stdout, message: str) -> None:
    if stdout is not None:
        stdout.write(message)


@transaction.atomic
def seed_database(
    respondents: int,
    ratings_per_respondent: int = 10,
    seed: int = 42,
    stdout=None,
) -> None:
    """Replace all survey data with a fresh generated dataset.

    The same `seed` always produces the same data, so tests and demos are
    repeatable. Summary tables are rebuilt at the end so they can never be
    left out of date.
    """
    rng = random.Random(seed)
    # Comments draw from their own generator, so adding them left every other
    # answer exactly as it was.
    comment_rng = random.Random(seed + 1)
    started = time.perf_counter()

    with connection.cursor() as cur:
        # Django creates foreign keys as "check at commit". If this runs inside
        # a transaction that already wrote rows (tests seed twice), those checks
        # are still pending and TRUNCATE refuses; run them now instead.
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute(
            "TRUNCATE survey_comment, survey_brandrating, survey_respondent,"
            " survey_respondentsummary, survey_ratingsummary, survey_wave, survey_brand"
            " RESTART IDENTITY CASCADE"
        )
        # Fixed ids (1..N) keep the generated data easy to reason about.
        cur.executemany(
            "INSERT INTO survey_brand (id, slug, name) VALUES (%s, %s, %s)",
            [(i + 1, slug, name) for i, (slug, name) in enumerate(BRANDS)],
        )
        cur.executemany(
            "INSERT INTO survey_wave (id, month) VALUES (%s, %s)",
            [(i + 1, month) for i, month in enumerate(WAVES)],
        )

    drop_wave_index = WAVES.index(VELORA_DROP_FROM)

    for start in range(0, respondents, BATCH):
        count = min(BATCH, respondents - start)
        respondent_lines: list[str] = []
        rating_lines: list[str] = []
        comment_lines: list[str] = []
        for offset in range(count):
            respondent_id = start + offset + 1
            # Spread respondents evenly across the waves.
            wave_index = (respondent_id - 1) * len(WAVES) // respondents
            progress = wave_index / (len(WAVES) - 1)  # 0.0 first wave … 1.0 last wave

            person = generate_respondent(
                rng, progress, after_velora_drop=wave_index >= drop_wave_index,
                ratings_per_respondent=ratings_per_respondent,
            )
            respondent_lines.append(
                f"{respondent_id}\t{wave_index + 1}\t{person.age_band}\t{person.gender}"
                f"\t{person.region}\t{person.fuel_type}\t{person.current_brand}\t{person.intent}"
                f"\t{person.nps}\t{person.satisfaction}\n"
            )
            comment = generate_comment(
                comment_rng, person.nps, person.age_band, person.fuel_type,
                BRANDS[person.current_brand - 1][1],
            )
            if comment:
                comment_lines.append(f"{respondent_id}\t{comment}\t{code_comment(comment)}\n")
            for brand, aware, considered, preferred in person.ratings:
                rating_lines.append(
                    f"{respondent_id}\t{brand}\t{_pg_bool(aware)}\t{_pg_bool(considered)}"
                    f"\t{_pg_bool(preferred)}\n"
                )

        with connection.cursor() as cur:
            with cur.copy(
                "COPY survey_respondent (id, wave_id, age_band, gender, region, fuel_type,"
                " current_brand_id, intent, nps, satisfaction) FROM STDIN"
            ) as copy:
                copy.write("".join(respondent_lines))
            with cur.copy(
                "COPY survey_brandrating (respondent_id, rated_brand_id, aware, considered,"
                " preferred) FROM STDIN"
            ) as copy:
                copy.write("".join(rating_lines))
            with cur.copy("COPY survey_comment (respondent_id, text, theme) FROM STDIN") as copy:
                copy.write("".join(comment_lines))
        _say(stdout, f"  {start + count:,} / {respondents:,} respondents")

    with connection.cursor() as cur:
        # We inserted explicit ids, so move the id counters past them.
        for table in ("survey_brand", "survey_wave", "survey_respondent"):
            cur.execute(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'),"
                f" (SELECT COALESCE(MAX(id), 1) FROM {table}))"
            )

        # Fresh statistics so the query planner knows how big the tables now are.
        cur.execute("ANALYZE survey_respondent")
        cur.execute("ANALYZE survey_brandrating")
        cur.execute("ANALYZE survey_comment")

    # Weight each wave to the UK population, then rebuild the summaries
    # (always, so they can never describe old data).
    apply_weights()
    counts = rebuild_summaries()
    _say(stdout, f"  summaries: {counts}")

    ensure_demo_user()
    _say(stdout, f"Seeded {respondents:,} respondents in {time.perf_counter() - started:.1f}s")


_BRAND_IDS = list(range(1, len(_BRAND_PROFILES) + 1))  # brands are inserted with ids 1..20
_MARKET_WEIGHTS = [p[2] for p in _BRAND_PROFILES]
_VELORA_ID = BRANDS.index(("velora", "Velora")) + 1


@dataclass
class FakeRespondent:
    age_band: str
    gender: str
    region: str
    fuel_type: str
    current_brand: int  # brand id
    intent: str
    nps: int
    satisfaction: int
    ratings: list[tuple[int, bool, bool, bool]]  # (brand id, aware, considered, preferred)


def generate_respondent(
    rng: random.Random,
    progress: float,
    after_velora_drop: bool,
    ratings_per_respondent: int = 10,
) -> FakeRespondent:
    """One made-up survey answer.

    `progress` runs from 0.0 (first wave) to 1.0 (last wave) and drives the
    EV trend; later months can go past 1.0. Used by the seed and by
    `sample_wave_csv`, which writes a new month to try the CSV import with.
    """
    age = rng.choices(_AGE, _AGE_WEIGHTS)[0]
    gender = rng.choices(_GENDER, _GENDER_WEIGHTS)[0]
    region = rng.choices(_REGION, _REGION_WEIGHTS)[0]
    ev_share = 0.05 + 0.20 * progress
    if rng.random() < ev_share:
        fuel = FuelType.ELECTRIC.value
    else:
        fuel = rng.choices(_NON_EV_FUELS, _NON_EV_WEIGHTS)[0].value
    profile = (age, gender, region, fuel)
    appeal = [_appeal(slug, profile) for slug, _ in BRANDS]
    weights = [w * a for w, a in zip(_MARKET_WEIGHTS, appeal, strict=True)]
    current = rng.choices(_BRAND_IDS, weights)[0]
    intent = rng.choices(_INTENT, _INTENT_WEIGHTS)[0]

    nps_mean = _BRAND_PROFILES[current - 1][3]
    nps = _clamp(rng.gauss(nps_mean, 2.0), 0, 10)
    satisfaction = _clamp(1 + nps * 0.4 + _AGE_SAT_BONUS[age] + rng.gauss(0, 0.6), 1, 5)

    # Each respondent rates their own brand plus a random set of others.
    ratings = []
    others = rng.sample([b for b in _BRAND_IDS if b != current], ratings_per_respondent - 1)
    for brand in [current, *others]:
        if brand == current:
            # Loyalty follows the owner's score: a 10 nearly always sticks
            # with the brand, a 0 usually looks elsewhere. (Same number of
            # random draws as before, so every other answer is unchanged.)
            aware, considered = True, rng.random() < 0.45 + 0.05 * nps
            preferred = considered and rng.random() < 0.25 + 0.06 * nps
        else:
            _, _, _, _, awareness, consideration = _BRAND_PROFILES[brand - 1]
            if brand == _VELORA_ID and after_velora_drop:
                consideration *= 0.5
            # Square root: appeal matters for consideration, but less than for ownership.
            consideration = min(0.95, consideration * appeal[brand - 1] ** 0.5)
            aware = rng.random() < awareness
            considered = aware and rng.random() < consideration
            preferred = considered and rng.random() < 0.3
        ratings.append((brand, aware, considered, preferred))
    return FakeRespondent(age, gender, region, fuel, current, intent, nps, satisfaction, ratings)


def _pg_bool(value: bool) -> str:
    return "t" if value else "f"


def ensure_demo_user():
    """The shared demo account behind the username/password form.

    "Try the demo" creates a temporary account per visitor instead
    (api/views.py), so one visitor's saved views never show up for another.
    """
    user, _ = get_user_model().objects.get_or_create(username=DEMO_USERNAME)
    user.set_password(DEMO_PASSWORD)
    user.save()
    token, _ = Token.objects.get_or_create(user=user)
    return token
