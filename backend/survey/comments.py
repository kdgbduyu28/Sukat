"""Open-ended answers ("verbatims"): why people scored their brand as they did.

Surveys end with a free-text question, here "What's the main reason for your
score?". Researchers then "code" the answers into themes so they can be
counted, and read a few of each to hear the voice behind the numbers.

* `code_comment` is the coder: keywords → theme. The CSV import uses it on
  real text; the seed uses it too, so generated comments are tagged the same
  way as imported ones.
* `generate_comment` writes a made-up answer that fits the respondent: a
  promoter praises, a detractor complains, EV drivers talk about range and
  charging more, older drivers about comfort, younger ones about price.

Searching the text uses Postgres full-text search (see models.Comment).
"""

from __future__ import annotations

import random
import re

COMMENT_RATE = 0.25  # share of respondents who answer the open question
MAX_LENGTH = 300

THEME_LABELS = {
    "reliability": "Reliability",
    "price": "Price and running costs",
    "comfort": "Comfort and space",
    "tech": "Tech and infotainment",
    "range": "Range and charging",
    "dealer": "Dealer and service",
    "other": "Other",
}

# Words that mark each theme, matched as whole-word prefixes ("charg" →
# charge, charging, charger). Checked in order; the most hits wins.
_KEYWORDS = {
    "reliability": [
        "reliab", "broke", "break", "fault", "warning light", "never let", "garage", "recall",
    ],
    "price": [
        "price", "expensive", "cheap", "afford", "value", "insurance", "fuel bill",
        "running cost", "money",
    ],
    "comfort": ["comfort", "seat", "space", "roomy", "quiet", "smooth", "ride", "boot", "legroom"],
    "tech": [
        "screen", "app", "software", "sat nav", "infotainment", "bluetooth", "update", "tech",
        "carplay",
    ],
    "range": ["range", "charg", "battery", "miles per", "plug"],
    "dealer": ["dealer", "service", "salesm", "staff", "warranty", "servic", "showroom"],
}
_PATTERNS = {
    theme: re.compile(r"\b(" + "|".join(re.escape(w) for w in words) + ")", re.IGNORECASE)
    for theme, words in _KEYWORDS.items()
}


def code_comment(text: str) -> str:
    """The theme a comment is mostly about, or "other"."""
    hits = {theme: len(pattern.findall(text)) for theme, pattern in _PATTERNS.items()}
    theme, count = max(hits.items(), key=lambda item: item[1])
    return theme if count else "other"


_GOOD = {
    "reliability": [
        "Never let me down in {years} years. Reliable as anything.",
        "Not a single fault since I bought it, just services.",
        "Reliability is the reason I'd buy another {brand}.",
        "Starts every morning, no warning lights, no surprises at the garage.",
    ],
    "price": [
        "Great value for the money, and cheap to insure.",
        "Running costs are low and it held its price well.",
        "Affordable to buy and the fuel bills are reasonable.",
        "Hard to beat for the price.",
    ],
    "comfort": [
        "Really comfortable on long drives, the seats are excellent.",
        "Loads of space for the kids and a huge boot.",
        "Quiet, smooth ride. My back thanks me on the motorway.",
        "Roomy inside with plenty of legroom in the back.",
    ],
    "tech": [
        "The screen and app just work, and CarPlay connects every time.",
        "Love the tech, software updates keep adding features.",
        "Sat nav is spot on and the bluetooth never drops.",
        "Infotainment is the best I've used in any car.",
    ],
    "range": [
        "Range is better than advertised and charging at home is easy.",
        "Charges quickly and the battery has barely aged.",
        "Plug in overnight and I never worry about range.",
        "I get more miles per charge than I expected.",
    ],
    "dealer": [
        "The dealer has been brilliant, service is always on time.",
        "Staff at the showroom were helpful and never pushy.",
        "Warranty claim was sorted in a day by the dealer.",
        "Servicing is easy to book and the service desk is friendly.",
    ],
}
_BAD = {
    "reliability": [
        "Broke down twice in the first year.",
        "Constant warning lights and trips to the garage.",
        "Too many faults for a car this new, and a recall on top.",
        "Reliability has been poor, I don't trust it on long trips.",
    ],
    "price": [
        "Too expensive for what you get.",
        "Insurance and running costs are far higher than I expected.",
        "Poor value, it lost money faster than any car I've owned.",
        "The fuel bill is shocking.",
    ],
    "comfort": [
        "Seats are uncomfortable after an hour.",
        "Not enough space in the back and the boot is tiny.",
        "Noisy on the motorway and the ride is harsh.",
        "Cramped inside, no legroom for adults in the back.",
    ],
    "tech": [
        "The screen is slow and the app keeps logging me out.",
        "Software is buggy, every update breaks something.",
        "Sat nav is useless and bluetooth drops constantly.",
        "Infotainment is confusing, too much hidden in menus.",
    ],
    "range": [
        "Range drops badly in winter and public charging is a nightmare.",
        "Charging takes far too long on the motorway.",
        "The battery range is nowhere near what was promised.",
        "Plugs at work are always taken and the range makes me anxious.",
    ],
    "dealer": [
        "The dealer has been a nightmare, service always late.",
        "Pushy salesman and nobody calls back after the sale.",
        "Warranty claim dragged on for months with the dealer.",
        "Servicing is overpriced and the staff don't listen.",
    ],
}
_MEH = [
    "It does the job, nothing special.",
    "Fine for getting around, no strong feelings.",
    "Okay overall but I'd look around next time.",
    "Gets me from A to B.",
]


def _theme_weights(age_band: str, fuel_type: str) -> dict[str, float]:
    # Range and charging only come up for cars that plug in.
    weights = {"reliability": 3.0, "price": 3.0, "comfort": 2.0, "tech": 1.5, "range": 0.0,
               "dealer": 1.5}
    if fuel_type in ("electric", "plugin_hybrid"):
        weights["range"] = 4.0 if fuel_type == "electric" else 1.5
        weights["tech"] += 1.0
    if age_band in ("18-24", "25-34"):
        weights["price"] += 2.0
        weights["tech"] += 1.0
    if age_band in ("55-64", "65+"):
        weights["comfort"] += 2.0
        weights["dealer"] += 1.0
    return weights


def generate_comment(
    rng: random.Random, nps: int, age_band: str, fuel_type: str, brand_name: str
) -> str | None:
    """A made-up answer to "What's the main reason for your score?", or None."""
    if rng.random() >= COMMENT_RATE:
        return None
    if 7 <= nps <= 8 and rng.random() < 0.5:
        return rng.choice(_MEH)
    weights = _theme_weights(age_band, fuel_type)
    theme = rng.choices(list(weights), list(weights.values()))[0]
    positive = nps >= 9 or (7 <= nps <= 8 and rng.random() < 0.6)
    text = rng.choice((_GOOD if positive else _BAD)[theme])
    return text.format(brand=brand_name, years=rng.randint(2, 9))
