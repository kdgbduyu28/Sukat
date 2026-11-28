from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from survey.importer import import_wave
from survey.models import ImportJob


class Command(BaseCommand):
    help = "Load one survey month from a CSV file (format: see survey/importer.py)."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--month", required=True, help="YYYY-MM")

    def handle(self, *args, path, month, **options):
        try:
            month_date = datetime.strptime(month, "%Y-%m").date()
        except ValueError:
            raise CommandError("--month must look like 2026-12") from None
        job = import_wave(month_date, Path(path).read_bytes(), Path(path).name)
        if job.status == ImportJob.Status.FAILED:
            raise CommandError("Rejected:\n  " + "\n  ".join(job.errors))
        self.stdout.write(f"Loaded {job.rows:,} respondents for {month} in {job.seconds}s")
