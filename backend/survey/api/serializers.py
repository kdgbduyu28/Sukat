"""Validation for query parameters and the shape of API responses.

All metric endpoints share one filter serializer, so every filter is
validated the same way and a bad value always gives a 400 that names the
field, never a 500.
"""

from datetime import date, datetime

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from ..choices import AgeBand, FuelType, Gender, Region
from ..metrics import DIMENSION_CHOICES, MetricFilters
from ..models import Annotation, Brand, Comment, Notification, Respondent, SavedView, Wave


def brand_slugs() -> list[str]:
    return list(Brand.objects.values_list("slug", flat=True))


@extend_schema_field(OpenApiTypes.STR)
class CommaListField(serializers.Field):
    """A comma-separated list such as `petrol,electric`.

    Forgiving about formatting (spaces, empty items, repeats) but strict
    about values: anything not in `choices` is rejected.
    """

    def __init__(self, choices, **kwargs):
        # `choices` may be a callable so brand slugs are read when validating.
        self.choices = choices
        kwargs.setdefault("required", False)
        super().__init__(**kwargs)

    def to_internal_value(self, data) -> tuple[str, ...]:
        items: list[str] = []
        for part in str(data).split(","):
            value = part.strip()
            if value and value not in items:
                items.append(value)
        allowed = self.choices() if callable(self.choices) else list(self.choices)
        unknown = [value for value in items if value not in allowed]
        if unknown:
            raise serializers.ValidationError(
                f"Unknown value(s): {', '.join(unknown)}. Allowed: {', '.join(allowed)}."
            )
        return tuple(items)

    def to_representation(self, value):
        return ",".join(value)


@extend_schema_field(OpenApiTypes.STR)
class MonthField(serializers.Field):
    """A survey month written as `YYYY-MM`."""

    def to_internal_value(self, data) -> date:
        try:
            return datetime.strptime(str(data), "%Y-%m").date()
        except ValueError:
            raise serializers.ValidationError("Use the format YYYY-MM, e.g. 2025-06.") from None

    def to_representation(self, value: date) -> str:
        return value.strftime("%Y-%m")


class MetricFilterSerializer(serializers.Serializer):
    wave_from = MonthField(required=False)
    wave_to = MonthField(required=False)
    age_band = CommaListField(AgeBand.values)
    gender = CommaListField(Gender.values)
    region = CommaListField(Region.values)
    fuel_type = CommaListField(FuelType.values)
    current_brand = CommaListField(
        brand_slugs, help_text="People who currently drive these brands."
    )
    weighted = serializers.BooleanField(
        default=False,
        help_text="Weight respondents to the UK population (age, gender, region).",
    )
    rolling = serializers.ChoiceField(
        [1, 3],
        default=1,
        help_text="Trends only: pool each point with the months before it (3 = rolling "
        "3-month average). Changes are then tested against the previous non-overlapping window.",
    )
    confidence = serializers.ChoiceField(
        [90, 95, 99],
        default=95,
        help_text="Confidence level for significance marks and margins of error, in %.",
    )
    source = serializers.ChoiceField(
        ["auto", "raw", "summary"],
        default="auto",
        help_text="auto uses the summary tables when they can answer; raw forces the full tables.",
    )

    def validate(self, attrs):
        start, end = attrs.get("wave_from"), attrs.get("wave_to")
        if start and end and start > end:
            raise serializers.ValidationError(
                {"wave_to": "Must be the same as or after wave_from."}
            )
        return attrs

    def to_filters(self) -> MetricFilters:
        v = self.validated_data
        return MetricFilters(
            wave_from=v.get("wave_from"),
            wave_to=v.get("wave_to"),
            age_bands=v.get("age_band", ()),
            genders=v.get("gender", ()),
            regions=v.get("region", ()),
            fuel_types=v.get("fuel_type", ()),
            current_brands=v.get("current_brand", ()),
            weighted=v.get("weighted", False),
            rolling=int(v.get("rolling", 1)),
            confidence=int(v.get("confidence", 95)),
        )


class NpsTrendParams(MetricFilterSerializer):
    brands = CommaListField(brand_slugs, help_text="Brands to chart. Default: the five largest.")


class BreakdownParams(MetricFilterSerializer):
    metric = serializers.ChoiceField(["nps", "consideration"])
    by = serializers.ChoiceField(list(DIMENSION_CHOICES))
    brand = serializers.SlugField(
        required=False,
        help_text="For consideration: the brand rated. For nps: limit to people who drive it.",
    )

    def validate_brand(self, value):
        if value not in brand_slugs():
            raise serializers.ValidationError(f"Unknown brand: {value}.")
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if attrs.get("metric") == "consideration" and not attrs.get("brand"):
            raise serializers.ValidationError({"brand": "Required when metric is consideration."})
        return attrs


class CrosstabParams(MetricFilterSerializer):
    rows = serializers.ChoiceField(list(DIMENSION_CHOICES), help_text="Question down the side.")
    cols = serializers.ChoiceField(list(DIMENSION_CHOICES), help_text="Question across the top.")
    metric = serializers.ChoiceField(["aware", "consideration", "preference", "nps"])
    brand = serializers.SlugField(
        required=False,
        help_text="Required except for nps, where it limits to people who drive it.",
    )

    def validate_brand(self, value):
        if value not in brand_slugs():
            raise serializers.ValidationError(f"Unknown brand: {value}.")
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if attrs.get("rows") == attrs.get("cols"):
            raise serializers.ValidationError({"cols": "Pick a different question from rows."})
        if attrs.get("metric") != "nps" and not attrs.get("brand"):
            raise serializers.ValidationError({"brand": "Required for this metric."})
        return attrs


class RespondentSerializer(serializers.ModelSerializer):
    wave = serializers.CharField(source="wave.label")
    current_brand = serializers.SlugRelatedField(slug_field="slug", read_only=True)

    class Meta:
        model = Respondent
        fields = [
            "id", "wave", "age_band", "gender", "region", "fuel_type", "current_brand", "nps",
            "satisfaction",
        ]


# --- response shapes (used only to document the API in Swagger) --------------


class EnvelopeMetaSerializer(serializers.Serializer):
    n = serializers.IntegerField(help_text="Respondents the numbers are based on.")
    low_base = serializers.BooleanField(help_text="True when n is under 50.")
    source = serializers.ChoiceField(["raw", "summary"])
    weighted = serializers.BooleanField()
    cached = serializers.BooleanField(help_text="Served from the cache (query_ms is the original).")
    query_ms = serializers.FloatField()


class ChangeFields(serializers.Serializer):
    change = serializers.FloatField(allow_null=True, help_text="Change since `vs_wave`.")
    significant = serializers.BooleanField(help_text="True when the change is real at 95%.")
    vs_wave = serializers.CharField(allow_null=True, help_text="The month compared against.")


class NpsTrendRowSerializer(ChangeFields):
    wave = serializers.CharField()
    window_start = serializers.CharField(help_text="First month pooled into this point.")
    brand = serializers.CharField()
    nps = serializers.FloatField(allow_null=True)
    moe = serializers.FloatField(allow_null=True, help_text="95% margin of error, ± NPS points.")
    n = serializers.IntegerField()
    low_base = serializers.BooleanField()


class FunnelRowSerializer(serializers.Serializer):
    brand = serializers.CharField()
    name = serializers.CharField()
    shown = serializers.IntegerField()
    considered = serializers.FloatField(help_text="Effective count, for significance tests.")
    shown_base = serializers.FloatField(help_text="Effective base, for significance tests.")
    aware_pct = serializers.FloatField()
    considered_pct = serializers.FloatField()
    considered_moe = serializers.FloatField(
        allow_null=True, help_text="95% margin of error, ± percentage points."
    )
    preferred_pct = serializers.FloatField()


class BrandNpsRowSerializer(serializers.Serializer):
    brand = serializers.CharField()
    name = serializers.CharField()
    nps = serializers.FloatField(allow_null=True)
    n = serializers.IntegerField()
    base = serializers.FloatField(help_text="Effective base, for significance tests.")
    promoters = serializers.FloatField(help_text="Effective count.")
    detractors = serializers.FloatField(help_text="Effective count.")
    low_base = serializers.BooleanField()


class FunnelTrendRowSerializer(ChangeFields):
    wave = serializers.CharField()
    window_start = serializers.CharField(help_text="First month pooled into this point.")
    shown = serializers.IntegerField()
    aware_pct = serializers.FloatField()
    considered_pct = serializers.FloatField()
    considered_moe = serializers.FloatField(
        allow_null=True, help_text="95% margin of error, ± percentage points."
    )
    preferred_pct = serializers.FloatField()
    low_base = serializers.BooleanField()


class ProfileRowSerializer(serializers.Serializer):
    dimension = serializers.CharField()
    segment = serializers.CharField()
    drivers_pct = serializers.FloatField()
    market_pct = serializers.FloatField()
    n = serializers.IntegerField()


def _section(name, row_serializer):
    return type(
        name,
        (serializers.Serializer,),
        {"data": row_serializer(many=True), "meta": EnvelopeMetaSerializer()},
    )


class BrandRefSerializer(serializers.Serializer):
    slug = serializers.CharField()
    name = serializers.CharField()


class RankSerializer(serializers.Serializer):
    nps = serializers.IntegerField(allow_null=True)
    consideration = serializers.IntegerField(allow_null=True)
    of = serializers.IntegerField()


class OwnerRowSerializer(serializers.Serializer):
    group = serializers.ChoiceField(["drivers", "market"])
    n = serializers.IntegerField()
    nps = serializers.FloatField(allow_null=True)
    promoters_pct = serializers.FloatField()
    passives_pct = serializers.FloatField()
    detractors_pct = serializers.FloatField()
    satisfaction = serializers.FloatField(allow_null=True, help_text="Mean, 1–5.")
    in_market_pct = serializers.FloatField(help_text="Buying their next car within 6 months.")
    low_base = serializers.BooleanField()


class BrandPageSerializer(serializers.Serializer):
    brand = BrandRefSerializer()
    funnel_trend = _section("FunnelTrendSection", FunnelTrendRowSerializer)()
    nps_trend = _section("NpsTrendSection", NpsTrendRowSerializer)()
    profile = _section("ProfileSection", ProfileRowSerializer)()
    owners = _section("OwnersSection", OwnerRowSerializer)()
    rank = RankSerializer()


class GroupValuesSerializer(serializers.Serializer):
    considered_pct = serializers.FloatField()
    considered_moe = serializers.FloatField(
        allow_null=True, help_text="95% margin of error, ± percentage points."
    )
    shown = serializers.IntegerField()
    nps = serializers.FloatField(allow_null=True)
    n = serializers.IntegerField()


class CompareRowSerializer(serializers.Serializer):
    brand = serializers.CharField()
    name = serializers.CharField()
    a = GroupValuesSerializer()
    b = GroupValuesSerializer()
    consider_diff = serializers.FloatField(help_text="A minus B, percentage points.")
    consider_significant = serializers.BooleanField()
    nps_diff = serializers.FloatField(allow_null=True, help_text="A minus B.")
    nps_significant = serializers.BooleanField()


class CompareMetaSerializer(serializers.Serializer):
    a = EnvelopeMetaSerializer()
    b = EnvelopeMetaSerializer()


class CompareSerializer(serializers.Serializer):
    data = CompareRowSerializer(many=True)
    meta = CompareMetaSerializer()


class BreakdownRowSerializer(serializers.Serializer):
    segment = serializers.CharField()
    value = serializers.FloatField(allow_null=True)
    n = serializers.IntegerField()
    low_base = serializers.BooleanField()


class OptionSerializer(serializers.Serializer):
    value = serializers.CharField()
    label = serializers.CharField()


class BrandOptionSerializer(serializers.Serializer):
    slug = serializers.CharField()
    name = serializers.CharField()


class MetaSerializer(serializers.Serializer):
    brands = BrandOptionSerializer(many=True)
    waves = serializers.ListField(child=serializers.CharField())
    age_bands = OptionSerializer(many=True)
    genders = OptionSerializer(many=True)
    regions = OptionSerializer(many=True)
    fuel_types = OptionSerializer(many=True)


# --- accounts and saved views ---------------------------------------------------


class MeSerializer(serializers.Serializer):
    username = serializers.CharField()
    visitor = serializers.BooleanField(help_text="A temporary demo account.")
    expires_at = serializers.DateTimeField(allow_null=True)


SAVED_VIEW_PAGES = (
    "/", "/brands", "/compare", "/crosstab", "/switching", "/insights", "/comments", "/market",
    "/versus",
)


class SavedViewSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedView
        fields = ["id", "name", "path", "query", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Give the view a name.")
        # The database enforces one name per owner too; checking here turns
        # a clash into a friendly 400 instead of an IntegrityError (500).
        owner = self.context["request"].user
        clash = SavedView.objects.filter(owner=owner, name=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("You already have a view with this name.")
        return value

    def validate_path(self, value):
        # Only the app's own pages: a saved view must never become a link elsewhere.
        if value in SAVED_VIEW_PAGES or (
            value.startswith("/brands/") and value[len("/brands/"):].replace("-", "").isalnum()
        ):
            return value
        raise serializers.ValidationError("Not a Sukat page.")

    def validate_query(self, value):
        return value.lstrip("?")

    def validate(self, attrs):
        if self.instance is None:
            owner = self.context["request"].user
            if SavedView.objects.filter(owner=owner).count() >= SavedView.MAX_PER_USER:
                raise serializers.ValidationError(
                    f"You can keep up to {SavedView.MAX_PER_USER} saved views."
                )
        return attrs


# --- crosstab and movers ------------------------------------------------------


class CrosstabCellSerializer(serializers.Serializer):
    row = serializers.CharField()
    col = serializers.CharField()
    value = serializers.FloatField(allow_null=True)
    n = serializers.IntegerField()
    low_base = serializers.BooleanField()
    sig = serializers.ChoiceField(
        ["higher", "lower"], allow_null=True, help_text="Against the rest of the table, at 95%."
    )


class CrosstabMarginSerializer(serializers.Serializer):
    value = serializers.CharField()
    total = serializers.FloatField(allow_null=True)
    n = serializers.IntegerField()
    low_base = serializers.BooleanField()
    sig = serializers.ChoiceField(["higher", "lower"], allow_null=True)


class CrosstabTotalSerializer(serializers.Serializer):
    value = serializers.FloatField(allow_null=True)
    n = serializers.IntegerField()


class CrosstabSerializer(serializers.Serializer):
    rows = OptionSerializer(many=True)
    cols = OptionSerializer(many=True)
    cells = CrosstabCellSerializer(many=True)
    row_totals = CrosstabMarginSerializer(many=True)
    col_totals = CrosstabMarginSerializer(many=True)
    total = CrosstabTotalSerializer()
    meta = EnvelopeMetaSerializer()


class MoversSerializer(serializers.Serializer):
    latest = serializers.CharField(allow_null=True)
    previous = serializers.CharField(allow_null=True)
    data = CompareRowSerializer(many=True, help_text="a = latest month, b = previous month.")
    meta = EnvelopeMetaSerializer()


# --- watchlist, alerts, audience -------------------------------------------------


class WatchSerializer(serializers.Serializer):
    brand = serializers.SlugField()

    def validate_brand(self, value):
        if value not in brand_slugs():
            raise serializers.ValidationError(f"Unknown brand: {value}.")
        return value


class WatchlistSerializer(serializers.Serializer):
    brands = serializers.ListField(child=serializers.CharField())


class NotificationSerializer(serializers.ModelSerializer):
    brand = serializers.SlugRelatedField(slug_field="slug", read_only=True)
    brand_name = serializers.CharField(source="brand.name", read_only=True)
    wave = serializers.CharField(source="wave.label", read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id", "brand", "brand_name", "wave", "kind", "change", "value", "read", "created_at",
        ]


class NotificationsSerializer(serializers.Serializer):
    unread = serializers.IntegerField()
    items = NotificationSerializer(many=True)


class AudienceSerializer(serializers.Serializer):
    n = serializers.IntegerField(help_text="People in the sample.")
    share_pct = serializers.FloatField(help_text="Weighted share of everyone in the same months.")
    people = serializers.IntegerField(help_text="Estimated UK motorists (illustrative).")
    population = serializers.IntegerField()


# --- switching, notes, data dictionary -------------------------------------------


class SwitchingCellSerializer(serializers.Serializer):
    current = serializers.CharField(help_text="Brand they drive.")
    preferred = serializers.CharField(help_text="Brand they'd choose next.")
    value = serializers.FloatField(allow_null=True, help_text="% of those shown it.")
    n = serializers.IntegerField()
    low_base = serializers.BooleanField()
    sig = serializers.ChoiceField(["higher", "lower"], allow_null=True)


class SwitchingSerializer(serializers.Serializer):
    brands = serializers.ListField(child=serializers.DictField())
    cells = SwitchingCellSerializer(many=True)
    market = serializers.ListField(child=serializers.DictField())
    loyalty = serializers.ListField(child=serializers.DictField())
    meta = EnvelopeMetaSerializer()


class WaveLabelField(serializers.CharField):
    """A survey month such as 2026-03, which must be loaded."""

    def to_internal_value(self, data):
        label = super().to_internal_value(data)
        try:
            month = datetime.strptime(label, "%Y-%m").date()
        except ValueError:
            raise serializers.ValidationError("Use YYYY-MM, e.g. 2026-03.") from None
        wave = Wave.objects.filter(month=month).first()
        if wave is None:
            raise serializers.ValidationError(f"{label} isn't a loaded survey month.")
        return wave

    def to_representation(self, value):
        return value.label


class AnnotationSerializer(serializers.ModelSerializer):
    brand = serializers.SlugRelatedField(
        slug_field="slug", queryset=Brand.objects.all(), required=False, allow_null=True,
        help_text="Leave out for a note on every brand page.",
    )
    wave = WaveLabelField(help_text="Survey month, YYYY-MM.")

    class Meta:
        model = Annotation
        fields = ["id", "brand", "wave", "text", "created_at"]
        read_only_fields = ["created_at"]

    def validate_text(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Write something.")
        return value

    def validate(self, attrs):
        if self.instance is None:
            owner = self.context["request"].user
            if Annotation.objects.filter(owner=owner).count() >= Annotation.MAX_PER_USER:
                raise serializers.ValidationError(
                    f"You can keep up to {Annotation.MAX_PER_USER} notes."
                )
        return attrs


class WaveBaseSerializer(serializers.Serializer):
    wave = serializers.CharField()
    n = serializers.IntegerField(help_text="Respondents.")
    ratings = serializers.IntegerField(help_text="Brand ratings given.")
    effective_base = serializers.IntegerField(help_text="Weighted effective base, (Σw)² / Σw².")
    efficiency_pct = serializers.FloatField(help_text="Effective base as % of respondents.")


class WavesSerializer(serializers.Serializer):
    data = WaveBaseSerializer(many=True)


# --- insights ------------------------------------------------------------------


class InsightSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(["change", "trend", "segment"])
    brand = serializers.CharField()
    name = serializers.CharField()
    text = serializers.CharField()
    size = serializers.FloatField(help_text="Size of the difference, in points.")
    metric = serializers.CharField(required=False)
    direction = serializers.CharField(required=False)
    dimension = serializers.CharField(required=False)
    segment = serializers.CharField(required=False)


class InsightsSerializer(serializers.Serializer):
    latest = serializers.CharField(allow_null=True)
    items = InsightSerializer(many=True)
    meta = EnvelopeMetaSerializer()


# --- verbatims -----------------------------------------------------------------


class VerbatimParams(MetricFilterSerializer):
    q = serializers.CharField(
        required=False, allow_blank=True, max_length=100, trim_whitespace=True,
        help_text='Full-text search, web syntax: charging -slow, "sat nav", dealer OR service.',
    )
    theme = serializers.ChoiceField(Comment.Theme.values, required=False)
    sentiment = serializers.ChoiceField(["promoter", "passive", "detractor"], required=False)
    limit = serializers.IntegerField(min_value=1, max_value=50, default=20)
    offset = serializers.IntegerField(min_value=0, max_value=1000, default=0)


class VerbatimThemeSerializer(serializers.Serializer):
    theme = serializers.CharField()
    label = serializers.CharField()
    n = serializers.IntegerField()
    pct = serializers.FloatField(help_text="Share of matching comments.")
    nps = serializers.FloatField(allow_null=True, help_text="NPS of the people who wrote them.")


class VerbatimSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    text = serializers.CharField()
    theme = serializers.CharField()
    nps = serializers.IntegerField()
    brand = serializers.CharField()
    brand_name = serializers.CharField()
    wave = serializers.CharField()
    age_band = serializers.CharField()
    gender = serializers.CharField()
    region = serializers.CharField()
    fuel_type = serializers.CharField()


class VerbatimsSerializer(serializers.Serializer):
    themes = VerbatimThemeSerializer(many=True)
    items = VerbatimSerializer(many=True)
    total = serializers.IntegerField(help_text="Comments matching filters, search and sentiment.")
    matching = serializers.IntegerField(help_text="Of those, in the chosen theme.")
    meta = EnvelopeMetaSerializer()


# --- market shares and sample balance -------------------------------------------


class ShareTrendParams(MetricFilterSerializer):
    by = serializers.ChoiceField(["current_brand", "fuel_type"])


class ShareTrendRowSerializer(ChangeFields):
    wave = serializers.CharField()
    value = serializers.CharField(help_text="Brand slug or fuel type.")
    share_pct = serializers.FloatField()
    n = serializers.IntegerField(help_text="Respondents in this group that month.")


class SampleBalanceParams(serializers.Serializer):
    wave = MonthField(required=False, help_text="YYYY-MM; the latest month if left out.")


class SampleBalanceRowSerializer(serializers.Serializer):
    dimension = serializers.CharField()
    value = serializers.CharField()
    label = serializers.CharField()
    sample_pct = serializers.FloatField(help_text="Share of respondents, unweighted.")
    weighted_pct = serializers.FloatField()
    target_pct = serializers.FloatField(help_text="UK population share the weighting aims for.")
    n = serializers.IntegerField()


class SampleBalanceSerializer(serializers.Serializer):
    wave = serializers.CharField(allow_null=True)
    rows = SampleBalanceRowSerializer(many=True)
    n = serializers.IntegerField()


# --- planning tool --------------------------------------------------------------


class SampleSizeParams(serializers.Serializer):
    p = serializers.FloatField(
        min_value=1, max_value=99, default=30, help_text="Expected level, in %, e.g. 30."
    )
    change = serializers.FloatField(
        min_value=0.5, max_value=50, default=5, help_text="Change to detect, in points."
    )
    n = serializers.IntegerField(
        min_value=10, max_value=1_000_000, default=1000, help_text="People per group you have."
    )
    confidence = serializers.ChoiceField([90, 95, 99], default=95)
    power = serializers.ChoiceField([80, 90], default=80)
    efficiency = serializers.FloatField(
        min_value=10, max_value=100, required=False,
        help_text="Weighting efficiency in %; the latest survey month's if left out.",
    )


class SampleSizeSerializer(serializers.Serializer):
    needed = serializers.IntegerField(allow_null=True, help_text="People per group, unweighted.")
    needed_weighted = serializers.IntegerField(
        allow_null=True, help_text="Interviews per group once weighting's cost is allowed for."
    )
    detectable = serializers.FloatField(allow_null=True, help_text="Smallest change n can flag.")
    efficiency = serializers.FloatField()
    curve = serializers.ListField(child=serializers.DictField(), help_text="[{n, detectable}]")


# --- system status --------------------------------------------------------------


class SystemTableSerializer(serializers.Serializer):
    table = serializers.CharField()
    label = serializers.CharField()
    rows = serializers.IntegerField(help_text="Postgres' estimate from ANALYZE's sample.")
    size_bytes = serializers.IntegerField(help_text="Including indexes.")


class SystemImportSerializer(serializers.Serializer):
    month = serializers.CharField()
    status = serializers.CharField()
    rows = serializers.IntegerField()
    seconds = serializers.FloatField()
    created_at = serializers.DateTimeField()


class SystemSerializer(serializers.Serializer):
    database = serializers.DictField()
    tables = SystemTableSerializer(many=True)
    data = serializers.DictField()
    summaries = serializers.DictField()
    imports = SystemImportSerializer(many=True)
    cache = serializers.DictField()
