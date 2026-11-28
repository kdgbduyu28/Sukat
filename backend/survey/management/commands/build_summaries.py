import time

from django.core.management.base import BaseCommand

from survey.summaries import rebuild_summaries


class Command(BaseCommand):
    help = "Rebuild the summary tables from the raw survey data."

    def handle(self, *args, **options):
        started = time.perf_counter()
        counts = rebuild_summaries()
        for table, rows in counts.items():
            self.stdout.write(f"  {table}: {rows:,} rows")
        self.stdout.write(f"Rebuilt summaries in {time.perf_counter() - started:.1f}s")
