"""API views.

Every metric endpoint returns the same envelope:

    {"data": [...], "meta": {"n": 1234, "low_base": false,
                             "source": "summary", "query_ms": 3.2}}

`n` is how many respondents the numbers are based on, `low_base` warns
when that's too few to trust, `source` says whether the summary or raw tables
answered, and `query_ms` is how long the database work took.
"""

import csv
import time

from django.http import QueryDict, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import generics, serializers
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import CursorPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import metrics
from ..choices import AgeBand, FuelType, Gender, Region
from ..models import Brand, Wave
from ..seed import DEMO_USERNAME, ensure_demo_user
from .serializers import (
    BrandNpsRowSerializer,
    BrandPageSerializer,
    BreakdownParams,
    BreakdownRowSerializer,
    CompareSerializer,
    EnvelopeMetaSerializer,
    FunnelRowSerializer,
    MetaSerializer,
    MetricFilterSerializer,
    NpsTrendParams,
    NpsTrendRowSerializer,
    RespondentSerializer,
)
from .throttles import DemoLoginThrottle


def _envelope(name: str, row_serializer) -> object:
    """Describe the {data, meta} envelope for the API docs."""
    return inline_serializer(
        name, fields={"data": row_serializer(many=True), "meta": EnvelopeMetaSerializer()}
    )


class TokenLoginView(ObtainAuthToken):
    """POST username + password → {"token": "..."}.

    No authentication classes: logging in must not depend on an existing
    session. Otherwise a leftover admin session cookie triggers DRF's CSRF
    check and the login is refused with a 403.
    """

    authentication_classes = []


@extend_schema(
    request=None,
    responses=inline_serializer("DemoToken", fields={"token": serializers.CharField()}),
)
class DemoLoginView(APIView):
    """POST → the shared demo account's token, no password needed.

    The live demo is for visitors from a portfolio, most of whom won't type a
    username. The demo account can only read: the API has no write endpoints.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [DemoLoginThrottle]

    def post(self, request):
        token = Token.objects.filter(user__username=DEMO_USERNAME).first() or ensure_demo_user()
        return Response({"token": token.key})


@extend_schema(responses=inline_serializer("Health", fields={"ok": serializers.BooleanField()}))
class HealthView(APIView):
    """Liveness check for the host and the keep-awake job.

    It deliberately never touches the database: pinging it every few minutes
    keeps the web server warm without keeping the database awake (and using
    up its free compute hours).
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def get(self, request):
        return Response({"ok": True})


def _options(choices) -> list[dict]:
    return [{"value": c.value, "label": c.label} for c in choices]


@extend_schema(responses=MetaSerializer)
class MetaView(APIView):
    """Everything the filter bar needs to draw its options."""

    def get(self, request):
        return Response(
            {
                "brands": list(Brand.objects.values("slug", "name")),
                "waves": [wave.label for wave in Wave.objects.all()],
                "age_bands": _options(AgeBand),
                "genders": _options(Gender),
                "regions": _options(Region),
                "fuel_types": _options(FuelType),
            }
        )


def _timed(fn):
    """Run fn(); return its result and how long it took in milliseconds."""
    started = time.perf_counter()
    try:
        result = fn()
    except metrics.SourceUnavailable as exc:
        raise ValidationError({"source": [str(exc)]}) from exc
    return result, (time.perf_counter() - started) * 1000


def _meta(result: metrics.Result, query_ms: float) -> dict:
    return {
        "n": result.n,
        "low_base": metrics.is_low_base(result.n),
        "source": result.source,
        "query_ms": round(query_ms, 1),
    }


def _envelope_of(result: metrics.Result, query_ms: float) -> dict:
    return {"data": result.data, "meta": _meta(result, query_ms)}


def _filters(query, field: str | None = None):
    """Validate a query string's filters; errors are nested under `field` if given."""
    params = MetricFilterSerializer(data=query)
    if not params.is_valid():
        raise ValidationError({field: params.errors} if field else params.errors)
    return params.to_filters(), params.validated_data["source"]


class MetricView(APIView):
    """Shared plumbing: validate the query string, run the metric, wrap it."""

    params_class = MetricFilterSerializer

    def compute(self, params: dict, filters: metrics.MetricFilters, source) -> metrics.Result:
        raise NotImplementedError

    def get(self, request):
        params = self.params_class(data=request.query_params)
        params.is_valid(raise_exception=True)  # bad input → 400 naming the field
        result, query_ms = _timed(
            lambda: self.compute(
                params.validated_data, params.to_filters(), params.validated_data["source"]
            )
        )
        return Response(_envelope_of(result, query_ms))


@extend_schema(
    parameters=[NpsTrendParams], responses=_envelope("NpsTrend", NpsTrendRowSerializer)
)
class NpsTrendView(MetricView):
    """NPS per survey month for the brands people drive."""

    params_class = NpsTrendParams

    def compute(self, params, filters, source):
        return metrics.nps_trend(filters, brands=params.get("brands", ()), source=source)


@extend_schema(
    parameters=[MetricFilterSerializer], responses=_envelope("Funnel", FunnelRowSerializer)
)
class FunnelView(MetricView):
    """Awareness, consideration and preference for every brand."""

    def compute(self, params, filters, source):
        return metrics.funnel(filters, source=source)


@extend_schema(
    parameters=[BreakdownParams], responses=_envelope("Breakdown", BreakdownRowSerializer)
)
class BreakdownView(MetricView):
    """One metric split by one profile dimension."""

    params_class = BreakdownParams

    def compute(self, params, filters, source):
        return metrics.breakdown(
            filters,
            metric=params["metric"],
            by=params["by"],
            brand=params.get("brand"),
            source=source,
        )


@extend_schema(
    parameters=[MetricFilterSerializer], responses=_envelope("BrandNps", BrandNpsRowSerializer)
)
class BrandNpsView(MetricView):
    """NPS of every brand from its own drivers."""

    def compute(self, params, filters, source):
        return metrics.brand_nps(filters, source=source)


@extend_schema(parameters=[MetricFilterSerializer], responses=BrandPageSerializer)
class BrandPageView(APIView):
    """Everything the brand page shows, for one brand, under the current filters."""

    def get(self, request, slug):
        brand = get_object_or_404(Brand, slug=slug)
        filters, source = _filters(request.query_params)
        sections = {
            "funnel_trend": lambda: metrics.funnel_trend(filters, slug, source=source),
            "nps_trend": lambda: metrics.nps_trend(filters, brands=(slug,), source=source),
            "profile": lambda: metrics.driver_profile(filters, slug, source=source),
        }
        body = {"brand": {"slug": brand.slug, "name": brand.name}}
        for name, fn in sections.items():
            body[name] = _envelope_of(*_timed(fn))

        # Where the brand ranks among all brands, under the same filters.
        nps_rows, _ = _timed(lambda: metrics.brand_nps(filters, source=source))
        funnel_rows, _ = _timed(lambda: metrics.funnel(filters, source=source))
        by_nps = sorted(
            (r for r in nps_rows.data if r["nps"] is not None), key=lambda r: -r["nps"]
        )
        by_consider = [r["brand"] for r in funnel_rows.data]  # already best-first
        nps_order = [r["brand"] for r in by_nps]
        body["rank"] = {
            "nps": nps_order.index(slug) + 1 if slug in nps_order else None,
            "consideration": by_consider.index(slug) + 1 if slug in by_consider else None,
            "of": Brand.objects.count(),
        }
        return Response(body)


@extend_schema(
    parameters=[
        OpenApiParameter("a", str, description="Group A's filters as a query string"),
        OpenApiParameter("b", str, description="Group B's filters as a query string"),
    ],
    responses=CompareSerializer,
)
class CompareView(APIView):
    """Two groups side by side, with each difference tested for significance.

    Each group is a full filter query string of its own, so the groups can
    differ in anything, including survey months. Empty means everyone.
    """

    def get(self, request):
        group_a, _ = _filters(QueryDict(request.query_params.get("a", "")), "a")
        group_b, _ = _filters(QueryDict(request.query_params.get("b", "")), "b")
        result, query_ms = _timed(lambda: metrics.compare(group_a, group_b))
        return Response(
            {
                "data": result["data"],
                "meta": {
                    "a": _meta(result["a"], query_ms),
                    "b": _meta(result["b"], query_ms),
                },
            }
        )


class RespondentCursor(CursorPagination):
    """Keyset pagination: "rows after id X" instead of OFFSET.

    OFFSET 500000 makes Postgres walk past half a million rows to find the
    page; a cursor jumps straight there using the primary-key index, so
    every page is equally fast.
    """

    page_size = 25
    ordering = "-id"

    def decode_cursor(self, request):
        # The cursor is just base64 text, so anyone can edit it. A position
        # that isn't a whole number would otherwise reach the database query
        # and crash (500); treat it as an invalid page instead.
        cursor = super().decode_cursor(request)
        if cursor is not None and cursor.position is not None:
            try:
                int(cursor.position)
            except (TypeError, ValueError):
                raise NotFound("Invalid cursor") from None
        return cursor


@extend_schema(parameters=[MetricFilterSerializer])
class RespondentListView(generics.ListAPIView):
    """The raw respondents behind the current filters."""

    serializer_class = RespondentSerializer
    pagination_class = RespondentCursor

    def get_queryset(self):
        params = MetricFilterSerializer(data=self.request.query_params)
        params.is_valid(raise_exception=True)
        return metrics.respondents_queryset(params.to_filters())


EXPORT_LIMIT = 10_000


class _Echo:
    """A file-like object that hands back what's written, for streaming CSV."""

    def write(self, value):
        return value


@extend_schema(parameters=[MetricFilterSerializer], responses={(200, "text/csv"): str})
class RespondentExportView(APIView):
    """The respondents behind the filters as CSV, newest first, up to 10,000 rows.

    Streamed: rows go out as they're read from the database, so memory stays
    flat however big the export. `X-Total-Count` says how many matched and
    `X-Truncated` whether the cap cut the file short.
    """

    def get(self, request):
        filters, _ = _filters(request.query_params)
        qs = metrics.respondents_queryset(filters).order_by("-id")
        total = qs.count()
        labels = {
            "age_band": dict(AgeBand.choices),
            "gender": dict(Gender.choices),
            "region": dict(Region.choices),
            "fuel_type": dict(FuelType.choices),
        }

        def rows():
            writer = csv.writer(_Echo())
            yield writer.writerow(
                ["id", "wave", "age", "gender", "region", "fuel", "drives", "nps", "satisfaction"]
            )
            for r in qs[:EXPORT_LIMIT].iterator(chunk_size=2000):
                yield writer.writerow([
                    r.id, r.wave.label, labels["age_band"][r.age_band], labels["gender"][r.gender],
                    labels["region"][r.region], labels["fuel_type"][r.fuel_type],
                    r.current_brand.name, r.nps, r.satisfaction,
                ])

        response = StreamingHttpResponse(rows(), content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="sukat-respondents.csv"'
        response["X-Total-Count"] = str(total)
        response["X-Truncated"] = "true" if total > EXPORT_LIMIT else "false"
        return response
