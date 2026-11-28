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

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector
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
    # Survey weight (see weighting.py): how many "average people" this
    # respondent stands for, so the sample matches the UK population.
    weight = models.FloatField(db_default=1.0)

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
    # The same counts with each respondent counted as their weight, plus the
    # sum of squared weights, which gives the effective base size.
    weight_sum = models.FloatField(db_default=0)
    weight_sq_sum = models.FloatField(db_default=0)
    weighted_promoters = models.FloatField(db_default=0)
    weighted_detractors = models.FloatField(db_default=0)
    weighted_satisfaction = models.FloatField(db_default=0, help_text="Σ weight × satisfaction.")
    # "In the market": expects to buy their next car within six months.
    in_market = models.IntegerField(db_default=0)
    weighted_in_market = models.FloatField(db_default=0)

    def __str__(self):
        return f"{self.wave_id}/{self.current_brand_id}: {self.respondents} respondents"


class RatingSummary(ProfileFields):
    rated_brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name="+")
    shown = models.IntegerField()
    aware = models.IntegerField()
    considered = models.IntegerField()
    preferred = models.IntegerField()
    weighted_shown = models.FloatField(db_default=0)
    weighted_shown_sq = models.FloatField(db_default=0)
    weighted_aware = models.FloatField(db_default=0)
    weighted_considered = models.FloatField(db_default=0)
    weighted_preferred = models.FloatField(db_default=0)

    def __str__(self):
        return f"{self.wave_id}/{self.rated_brand_id}: {self.shown} shown"


class SwitchingSummary(models.Model):
    """Ratings counted per wave x brand driven x brand rated: the switching grid.

    The rating summary drops who drives what (it would multiply its size by
    20), so the switching matrix used to read all ten million raw ratings.
    This table keeps only month, current brand and rated brand: at most
    24 x 20 x 20 rows, enough for the matrix over any range of months.
    With profile filters (age, region...) the matrix still reads raw ratings.
    """

    wave = models.ForeignKey(Wave, on_delete=models.CASCADE, related_name="+")
    current_brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name="+")
    rated_brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name="+")
    shown = models.IntegerField()
    preferred = models.IntegerField()
    weighted_shown = models.FloatField()
    weighted_shown_sq = models.FloatField()
    weighted_preferred = models.FloatField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["wave", "current_brand", "rated_brand"], name="one_switching_cell"
            )
        ]

    def __str__(self):
        return f"{self.wave}: {self.current_brand} drivers rating {self.rated_brand}"


class SummaryBuild(models.Model):
    """One row per summary rebuild.

    The newest id is the "data version": cached dashboard answers include it
    in their cache key, so a rebuild makes every old answer unreachable at
    once, in every server process, with no cache clearing.
    """

    built_at = models.DateTimeField(auto_now_add=True)
    respondent_rows = models.IntegerField()
    rating_rows = models.IntegerField()

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"Build {self.pk} at {self.built_at:%Y-%m-%d %H:%M}"


class SavedView(models.Model):
    """A dashboard view someone named and kept: a page plus its query string."""

    MAX_PER_USER = 50

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_views"
    )
    name = models.CharField(max_length=80)
    path = models.CharField(max_length=100, help_text="Page, e.g. /brands/velora")
    query = models.CharField(max_length=2000, blank=True, help_text="Query string, no '?'")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="saved_view_name_per_owner")
        ]

    def __str__(self):
        return self.name


class ImportJob(models.Model):
    """A record of one wave CSV upload: what came in, and what happened."""

    class Status(models.TextChoices):
        DONE = "done", "Loaded"
        FAILED = "failed", "Rejected"

    month = models.DateField(help_text="Survey month the file was for.")
    filename = models.CharField(max_length=200)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    status = models.CharField(max_length=8, choices=Status.choices)
    rows = models.IntegerField(default=0, help_text="Respondents loaded.")
    errors = models.JSONField(default=list, blank=True, help_text="First problems found.")
    seconds = models.FloatField(db_default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.month:%Y-%m} · {self.filename} · {self.get_status_display()}"


class WatchedBrand(models.Model):
    """A brand someone wants to hear about when it moves."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="watched_brands"
    )
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["brand__name"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "brand"], name="watch_brand_once")
        ]

    def __str__(self):
        return f"{self.owner} watches {self.brand}"


class Notification(models.Model):
    """"Velora's consideration fell 9.8 points in 2026-12", for one person."""

    class Kind(models.TextChoices):
        CONSIDERATION = "consideration", "Consideration"
        NPS = "nps", "NPS"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name="+")
    wave = models.ForeignKey(Wave, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    change = models.FloatField(help_text="Points since the month before.")
    value = models.FloatField(null=True, help_text="The new value.")
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            # One alert per brand, month and metric, however often it's checked.
            models.UniqueConstraint(
                fields=["owner", "brand", "wave", "kind"], name="one_alert_per_change"
            )
        ]

    def __str__(self):
        return f"{self.brand} {self.kind} {self.change:+} ({self.wave})"


class Annotation(models.Model):
    """A note pinned to a survey month, like "price rise announced".

    Shown as a marker on that month in the trend charts, so a dip can be read
    next to what happened. Leave `brand` empty for a note on every brand page
    (a market event); notes are private to whoever wrote them.
    """

    MAX_PER_USER = 100

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="annotations"
    )
    brand = models.ForeignKey(
        Brand, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    wave = models.ForeignKey(Wave, on_delete=models.CASCADE, related_name="+")
    text = models.CharField(max_length=140)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["wave__month", "id"]
        indexes = [models.Index(fields=["owner", "brand"], name="annotation_owner_brand")]

    def __str__(self):
        return f"{self.wave}: {self.text}"


class Comment(models.Model):
    """A respondent's open-ended answer: "What's the main reason for your score?"

    `theme` is the coded topic (comments.code_comment). Searching uses
    Postgres full-text search: a GIN index on the text's tsvector, so a
    search over hundreds of thousands of comments doesn't scan them all.
    Queries must use the same expression (`SEARCH_VECTOR`) to hit the index.
    """

    class Theme(models.TextChoices):
        RELIABILITY = "reliability", "Reliability"
        PRICE = "price", "Price and running costs"
        COMFORT = "comfort", "Comfort and space"
        TECH = "tech", "Tech and infotainment"
        RANGE = "range", "Range and charging"
        DEALER = "dealer", "Dealer and service"
        OTHER = "other", "Other"

    respondent = models.OneToOneField(
        Respondent, on_delete=models.CASCADE, primary_key=True, related_name="comment"
    )
    text = models.CharField(max_length=300)
    theme = models.CharField(max_length=16, choices=Theme.choices)

    class Meta:
        indexes = [
            GinIndex(SearchVector("text", config="english"), name="comment_search"),
            models.Index(fields=["theme"], name="comment_theme"),
        ]

    def __str__(self):
        return self.text[:60]


SEARCH_VECTOR = SearchVector("text", config="english")
