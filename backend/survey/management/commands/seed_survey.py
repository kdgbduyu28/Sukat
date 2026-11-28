import time

from django.core.management.base import BaseCommand
from django.db import connection

from survey.seed import seed_database


class Command(BaseCommand):
    help = "Replace all survey data with a generated dataset (and rebuild summaries)."

    def add_arguments(self, parser):
        parser.add_argument("--respondents", type=int, default=1_000_000)
        parser.add_argument("--seed", type=int, default=42)

    def handle(self, *args, respondents, seed, **options):
        seed_database(respondents=respondents, seed=seed, stdout=self.stdout)

        # After a bulk load, VACUUM marks the new pages as "all visible" and
        # refreshes statistics. Measured on 10M ratings it made raw queries
        # about 3-17x faster (docs/performance.md). It can't run inside a
        # transaction, which is why it lives here and not in seed_database.
        started = time.perf_counter()
        with connection.cursor() as cur:
            cur.execute("VACUUM ANALYZE")
        self.stdout.write(f"VACUUM ANALYZE in {time.perf_counter() - started:.1f}s")
