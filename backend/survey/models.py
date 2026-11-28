"""Survey data model.

Raw data:
    Respondent   one completed survey (who they are + how they rate their car)
    BrandRating  one row per brand shown to a respondent (aware/considered/preferred)

Summary data (rebuilt from the raw tables by `summaries.rebuild_summaries`):
    RespondentSummary  respondents counted per wave x current brand x profile
    RatingSummary      ratings counted per wave x rated brand x profile

The summary tables reuse the respondent's dimension names (wave, age_band,
gender, region, fuel_type, current_brand), so one filter function works on
raw and summary querysets alike.
"""

from django.db import models

from .choices import AgeBand, FuelType, Gender, IntentWindow, Region


class Brand(models.Model):
    """A car brand. All names in this project are invented."""

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=50)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Wave(models.Model):
    """One monthly round of the survey."""

    month = models.DateField(unique=True, help_text="First day of the survey month.")

    class Meta:
        ordering = ["month"]

    def __str__(self):
        return self.label

    @property
    def label(self) -> str:
        return self.month.strftime("%Y-%m")


class ProfileFields(models.Model):
    """The profile columns every filterable table shares.

    Abstract: Django copies these fields into each child table; there is no
    "ProfileFields" table and no join.
    """

    wave = models.ForeignKey(Wave, on_delete=models.CASCADE)
    age_band = models.CharField(max_length=8, choices=AgeBand.choices)
    gender = models.CharField(max_length=8, choices=Gender.choices)
    region = models.CharField(max_length=20, choices=Region.choices)
    fuel_type = models.CharField(max_length=16, choices=FuelType.choices)

    class Meta:
        abstract = True


class Respondent(ProfileFields):
    current_brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="owners")
    intent = models.CharField(max_length=8, choices=IntentWindow.choices)
    nps = models.PositiveSmallIntegerField(help_text="0–10: how likely to recommend their brand.")
    satisfaction = models.PositiveSmallIntegerField(help_text="1–5 satisfaction with their car.")

    class Meta:
        constraints = [
            # The database itself rejects impossible scores, whatever writes them.
            models.CheckConstraint(condition=models.Q(nps__lte=10), name="nps_0_10"),
            models.CheckConstraint(
                condition=models.Q(satisfaction__gte=1, satisfaction__lte=5),
                name="satisfaction_1_5",
            ),
        ]

    def __str__(self):
        return f"Respondent {self.pk}"


class BrandRating(models.Model):
    respondent = models.ForeignKey(Respondent, on_delete=models.CASCADE, related_name="ratings")
    # Django indexes every foreign key by default. Measured on 10M rows, this
    # one was never used (dashboard queries read most brands' rows, so Postgres
    # scans instead), so it's switched off: 62 MB less, faster bulk loads.
    # See docs/performance.md.
    rated_brand = models.ForeignKey(
        Brand, on_delete=models.PROTECT, related_name="ratings", db_index=False
    )
    aware = models.BooleanField()
    considered = models.BooleanField()
    preferred = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["respondent", "rated_brand"], name="one_rating_per_brand"
            ),
            # Funnel order: you can't prefer a brand you wouldn't consider,
            # or consider one you've never heard of.
            models.CheckConstraint(
                condition=(
                    (models.Q(preferred=False) | models.Q(considered=True))
                    & (models.Q(considered=False) | models.Q(aware=True))
                ),
                name="funnel_order",
            ),
        ]

    def __str__(self):
        return f"{self.respondent_id} rates {self.rated_brand_id}"


class RespondentSummary(ProfileFields):
    current_brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name="+")
    respondents = models.IntegerField()
    promoters = models.IntegerField(help_text="Respondents scoring 9–10.")
    detractors = models.IntegerField(help_text="Respondents scoring 0–6.")
    satisfaction_sum = models.IntegerField()

    def __str__(self):
        return f"{self.wave_id}/{self.current_brand_id}: {self.respondents} respondents"


class RatingSummary(ProfileFields):
    rated_brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name="+")
    shown = models.IntegerField()
    aware = models.IntegerField()
    considered = models.IntegerField()
    preferred = models.IntegerField()

    def __str__(self):
        return f"{self.wave_id}/{self.rated_brand_id}: {self.shown} shown"
