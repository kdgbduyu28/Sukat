"""Write a made-up month of answers in the import format, to try the import with.

    python manage.py sample_wave_csv --month 2026-12 > wave-2026-12.csv
"""

import csv
import random
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError

from survey.comments import generate_comment
from survey.seed import BRANDS, WAVES, generate_respondent

LEVEL = {(False, False, False): "0", (True, False, False): "1",
         (True, True, False): "2", (True, True, True): "3"}


class Command(BaseCommand):
    help = "Print a sample wave CSV for the import."

    def add_arguments(self, parser):
        parser.add_argument("--month", required=True, help="YYYY-MM")
        parser.add_argument("--respondents", type=int, default=2000)
        parser.add_argument("--seed", type=int, default=99)

    def handle(self, *args, month, respondents, seed, **options):
        try:
            month_date = datetime.strptime(month, "%Y-%m").date()
        except ValueError:
            raise CommandError("--month must look like 2026-12") from None
        # Carry the seed's trends on: months after the last seeded wave
        # continue the EV rise (progress past 1.0).
        months_in = (month_date.year - WAVES[0].year) * 12 + month_date.month - WAVES[0].month
        progress = months_in / (len(WAVES) - 1)

        rng = random.Random(seed)
        comment_rng = random.Random(seed + 1)
        slugs = [slug for slug, _ in BRANDS]
        writer = csv.writer(self.stdout, lineterminator="\n")
        writer.writerow(["age_band", "gender", "region", "fuel_type", "current_brand",
                         "intent", "nps", "satisfaction", "comment", *slugs])
        for _ in range(respondents):
            person = generate_respondent(rng, progress, after_velora_drop=True)
            cells = dict.fromkeys(slugs, "")
            for brand_id, *levels in person.ratings:
                cells[slugs[brand_id - 1]] = LEVEL[tuple(levels)]
            writer.writerow([
                person.age_band, person.gender, person.region, person.fuel_type,
                slugs[person.current_brand - 1], person.intent, person.nps, person.satisfaction,
                generate_comment(
                    comment_rng, person.nps, person.age_band, person.fuel_type,
                    BRANDS[person.current_brand - 1][1],
                ) or "",
                *cells.values(),
            ])
