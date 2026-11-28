from django.core.management.base import BaseCommand

from survey.summaries import rebuild_summaries
from survey.weighting import apply_weights


class Command(BaseCommand):
    help = "Re-weight every wave to the population targets and rebuild the summaries."

    def handle(self, *args, **options):
        cells = apply_weights()
        rebuild_summaries()
        self.stdout.write(f"Weighted {cells:,} cells and rebuilt the summaries.")
