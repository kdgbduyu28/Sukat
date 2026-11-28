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
from ..models import Brand, Respondent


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
    query_ms = serializers.FloatField()


class ChangeFields(serializers.Serializer):
    change = serializers.FloatField(allow_null=True, help_text="Change since `vs_wave`.")
    significant = serializers.BooleanField(help_text="True when the change is real at 95%.")
    vs_wave = serializers.CharField(allow_null=True, help_text="The month compared against.")


class NpsTrendRowSerializer(ChangeFields):
    wave = serializers.CharField()
    brand = serializers.CharField()
    nps = serializers.FloatField(allow_null=True)
    n = serializers.IntegerField()
    low_base = serializers.BooleanField()


class FunnelRowSerializer(serializers.Serializer):
    brand = serializers.CharField()
    name = serializers.CharField()
    shown = serializers.IntegerField()
    considered = serializers.IntegerField()
    aware_pct = serializers.FloatField()
    considered_pct = serializers.FloatField()
    preferred_pct = serializers.FloatField()


class BrandNpsRowSerializer(serializers.Serializer):
    brand = serializers.CharField()
    name = serializers.CharField()
    nps = serializers.FloatField(allow_null=True)
    n = serializers.IntegerField()
    promoters = serializers.IntegerField()
    detractors = serializers.IntegerField()
    low_base = serializers.BooleanField()


class FunnelTrendRowSerializer(ChangeFields):
    wave = serializers.CharField()
    shown = serializers.IntegerField()
    aware_pct = serializers.FloatField()
    considered_pct = serializers.FloatField()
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


class BrandPageSerializer(serializers.Serializer):
    brand = BrandRefSerializer()
    funnel_trend = _section("FunnelTrendSection", FunnelTrendRowSerializer)()
    nps_trend = _section("NpsTrendSection", NpsTrendRowSerializer)()
    profile = _section("ProfileSection", ProfileRowSerializer)()
    rank = RankSerializer()


class GroupValuesSerializer(serializers.Serializer):
    considered_pct = serializers.FloatField()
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
