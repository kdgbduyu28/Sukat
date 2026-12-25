"""API views.

Every metric endpoint returns the same envelope:

    {"data": [...], "meta": {"n": 1234, "low_base": false,
                             "source": "summary", "query_ms": 3.2}}

`n` is how many respondents the numbers are based on, `low_base` warns
when that's too few to trust, `source` says whether the summary or raw tables
answered, and `query_ms` is how long the database work took.
"""

import csv
import dataclasses
import time
from datetime import timedelta
from secrets import token_hex

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.http import QueryDict, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import generics, serializers, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import CursorPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import metrics, stats
from ..alerts import check_latest_for
from ..choices import AgeBand, FuelType, Gender, Region
from ..insights import insights
from ..models import Annotation, Brand, Notification, SavedView, WatchedBrand, Wave
from ..system import status as system_status
from ..verbatims import verbatims
from .caching import cached_response
from .serializers import (
    AnnotationSerializer,
    AudienceSerializer,
    BrandNpsRowSerializer,
    BrandPageSerializer,
    BreakdownParams,
    BreakdownRowSerializer,
    CompareSerializer,
    CrosstabParams,
    CrosstabSerializer,
    EnvelopeMetaSerializer,
    FunnelRowSerializer,
    InsightsSerializer,
    MeSerializer,
    MetaSerializer,
    MetricFilterSerializer,
    MoversSerializer,
    NotificationSerializer,
    NotificationsSerializer,
    NpsTrendParams,
    NpsTrendRowSerializer,
    RespondentSerializer,
    SampleBalanceParams,
    SampleBalanceSerializer,
    SampleSizeParams,
    SampleSizeSerializer,
    SavedViewSerializer,
    ShareTrendParams,
    ShareTrendRowSerializer,
    SwitchingSerializer,
    SystemSerializer,
    VerbatimParams,
    VerbatimsSerializer,
    WatchlistSerializer,
    WatchSerializer,
    WavesSerializer,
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


VISITOR_PREFIX = "visitor-"
VISITOR_LIFETIME = timedelta(hours=24)


@extend_schema(
    request=None,
    responses=inline_serializer("DemoToken", fields={"token": serializers.CharField()}),
)
class DemoLoginView(APIView):
    """POST → a fresh temporary account and its token, no password needed.

    The live demo is for visitors from a portfolio, most of whom won't type a
    username. Each visitor gets an account of their own, so their saved views
    are theirs alone. Accounts last 24 hours; expired ones are deleted here,
    on the next demo sign-in, so the free server needs no scheduled job.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [DemoLoginThrottle]

    def post(self, request):
        users = get_user_model().objects
        users.filter(
            username__startswith=VISITOR_PREFIX,
            date_joined__lt=timezone.now() - VISITOR_LIFETIME,
        ).delete()  # cascades to their tokens and saved views
        visitor = users.create_user(f"{VISITOR_PREFIX}{token_hex(6)}")  # no usable password
        token = Token.objects.create(user=visitor)
        return Response({"token": token.key})


@extend_schema(responses=MeSerializer)
class MeView(APIView):
    """Who is signed in, and until when a temporary demo account lasts."""

    def get(self, request):
        user = request.user
        visitor = user.username.startswith(VISITOR_PREFIX)
        return Response(
            {
                "username": user.username,
                "visitor": visitor,
                "expires_at": user.date_joined + VISITOR_LIFETIME if visitor else None,
            }
        )


class SavedViewViewSet(viewsets.ModelViewSet):
    """List, save, rename and delete your own saved views.

    The queryset only ever contains the signed-in user's views, so someone
    else's view id is a 404, never a peek at their data.
    """

    serializer_class = SavedViewSerializer
    pagination_class = None  # at most SavedView.MAX_PER_USER rows

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation has no user
            return SavedView.objects.none()
        return SavedView.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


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


def _meta(result: metrics.Result, query_ms: float, weighted: bool) -> dict:
    return {
        "n": result.n,
        "low_base": metrics.is_low_base(result.n),
        "source": result.source,
        "weighted": weighted,
        "cached": False,  # caching.cached_response sets it
        "query_ms": round(query_ms, 1),
    }


def _envelope_of(result: metrics.Result, query_ms: float, weighted: bool) -> dict:
    return {"data": result.data, "meta": _meta(result, query_ms, weighted)}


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
        filters = params.to_filters()

        source = params.validated_data["source"]

        def compute():
            result, query_ms = _timed(lambda: self.compute(params.validated_data, filters, source))
            return _envelope_of(result, query_ms, filters.weighted)

        return cached_response(request, compute)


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
        return cached_response(request, lambda: self._body(brand, filters, source))

    def _body(self, brand, filters, source) -> dict:
        slug = brand.slug
        sections = {
            "funnel_trend": lambda: metrics.funnel_trend(filters, slug, source=source),
            "nps_trend": lambda: metrics.nps_trend(filters, brands=(slug,), source=source),
            "profile": lambda: metrics.driver_profile(filters, slug, source=source),
            "owners": lambda: metrics.owner_stats(filters, slug, source=source),
        }
        body = {"brand": {"slug": brand.slug, "name": brand.name}}
        for name, fn in sections.items():
            body[name] = _envelope_of(*_timed(fn), filters.weighted)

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
        return body


@extend_schema(
    parameters=[
        OpenApiParameter("a", str, description="Group A's filters as a query string"),
        OpenApiParameter("b", str, description="Group B's filters as a query string"),
        OpenApiParameter("weighted", bool, description="Weight both groups"),
    ],
    responses=CompareSerializer,
)
class CompareView(APIView):
    """Two groups side by side, with each difference tested for significance.

    Each group is a full filter query string of its own, so the groups can
    differ in anything, including survey months. Empty means everyone.
    """

    def get(self, request):
        # `weighted` and `confidence` apply to both groups, so they sit outside them.
        weighted = request.query_params.get("weighted") in ("1", "true", "True")
        confidence = request.query_params.get("confidence", "95")
        if confidence not in ("90", "95", "99"):
            raise ValidationError({"confidence": ["Must be 90, 95 or 99."]})
        how = {"weighted": weighted, "confidence": int(confidence)}
        group_a, _ = _filters(QueryDict(request.query_params.get("a", "")), "a")
        group_b, _ = _filters(QueryDict(request.query_params.get("b", "")), "b")
        group_a = dataclasses.replace(group_a, **how)
        group_b = dataclasses.replace(group_b, **how)

        def compute():
            result, query_ms = _timed(lambda: metrics.compare(group_a, group_b))
            return {
                "data": result["data"],
                "meta": {
                    "a": _meta(result["a"], query_ms, weighted),
                    "b": _meta(result["b"], query_ms, weighted),
                },
            }

        return cached_response(request, compute)


def _plain_meta(n: int, source: str, query_ms: float, weighted: bool) -> dict:
    return {
        "n": n, "low_base": metrics.is_low_base(n), "source": source, "weighted": weighted,
        "cached": False, "query_ms": round(query_ms, 1),
    }


@extend_schema(parameters=[CrosstabParams], responses=CrosstabSerializer)
class CrosstabView(APIView):
    """One metric with one profile question down the side and another across."""

    def get(self, request):
        params = CrosstabParams(data=request.query_params)
        params.is_valid(raise_exception=True)
        filters, v = params.to_filters(), params.validated_data

        def compute():
            table, query_ms = _timed(
                lambda: metrics.crosstab(
                    filters, v["rows"], v["cols"], v["metric"], v.get("brand"), v["source"]
                )
            )
            source = table.pop("source")
            table["meta"] = _plain_meta(table["total"]["n"], source, query_ms, filters.weighted)
            return table

        return cached_response(request, compute)


@extend_schema(parameters=[MetricFilterSerializer], responses=MoversSerializer)
class MoversView(APIView):
    """Each brand's latest month against the month before, biggest real changes first."""

    def get(self, request):
        filters, source = _filters(request.query_params)

        def compute():
            result, query_ms = _timed(lambda: metrics.movers(filters, source))
            meta = _plain_meta(result.pop("n"), result.pop("source"), query_ms, filters.weighted)
            return {**result, "meta": meta}

        return cached_response(request, compute)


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

    def perform_content_negotiation(self, request, force=False):
        # The renderers only know JSON, so asking for text/csv would be answered 406. The file is
        # streamed past them; they are only used for errors.
        return super().perform_content_negotiation(request, force=True)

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


# --- watchlist, alerts, audience -------------------------------------------------


def _watchlist(user) -> dict:
    return {"brands": list(user.watched_brands.values_list("brand__slug", flat=True))}


class WatchlistView(APIView):
    """GET your watched brands; POST {"brand": slug} to watch one."""

    @extend_schema(responses=WatchlistSerializer)
    def get(self, request):
        return Response(_watchlist(request.user))

    @extend_schema(request=WatchSerializer, responses=WatchlistSerializer)
    def post(self, request):
        params = WatchSerializer(data=request.data)
        params.is_valid(raise_exception=True)
        brand = Brand.objects.get(slug=params.validated_data["brand"])
        WatchedBrand.objects.get_or_create(owner=request.user, brand=brand)
        check_latest_for(request.user, brand)  # alert at once if it just moved
        return Response(_watchlist(request.user), status=201)


class UnwatchView(APIView):
    """DELETE /api/watchlist/<slug>/ stops watching a brand."""

    @extend_schema(responses=WatchlistSerializer)
    def delete(self, request, slug):
        WatchedBrand.objects.filter(owner=request.user, brand__slug=slug).delete()
        return Response(_watchlist(request.user))


class NotificationsView(APIView):
    """Your latest 30 alerts and how many are unread."""

    @extend_schema(responses=NotificationsSerializer)
    def get(self, request):
        mine = Notification.objects.filter(owner=request.user)
        items = mine.select_related("brand", "wave")[:30]
        return Response(
            {
                "unread": mine.filter(read=False).count(),
                "items": NotificationSerializer(items, many=True).data,
            }
        )


class NotificationsReadView(APIView):
    """POST marks all your alerts as read."""

    @extend_schema(request=None, responses=NotificationsSerializer)
    def post(self, request):
        Notification.objects.filter(owner=request.user, read=False).update(read=True)
        return NotificationsView().get(request)


@extend_schema(parameters=[MetricFilterSerializer], responses=AudienceSerializer)
class AudienceView(APIView):
    """How many people the filters describe, and roughly how many UK motorists."""

    def get(self, request):
        filters, _ = _filters(request.query_params)
        return cached_response(request, lambda: metrics.audience(filters))


# --- switching, notes, data dictionary -------------------------------------------


@extend_schema(parameters=[MetricFilterSerializer], responses=SwitchingSerializer)
class SwitchingView(APIView):
    """For each brand's drivers, the share who prefer each brand: loyalty and switching."""

    def get(self, request):
        filters, source = _filters(request.query_params)

        def compute():
            result, query_ms = _timed(lambda: metrics.switching(filters, source))
            meta = _plain_meta(result.pop("n"), result.pop("source"), query_ms, filters.weighted)
            return {**result, "meta": meta}

        return cached_response(request, compute)


@extend_schema(
    parameters=[OpenApiParameter("brand", str, description="Notes for this brand page.")]
)
class AnnotationViewSet(viewsets.ModelViewSet):
    """Your notes pinned to survey months.

    `?brand=<slug>` lists that brand's notes plus the market-wide ones (no
    brand), which is what a brand page shows. Like saved views, only your
    own notes are ever visible.
    """

    serializer_class = AnnotationSerializer
    pagination_class = None  # at most Annotation.MAX_PER_USER rows
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation has no user
            return Annotation.objects.none()
        mine = Annotation.objects.filter(owner=self.request.user).select_related("brand", "wave")
        brand = self.request.query_params.get("brand")
        if brand and self.action == "list":
            mine = mine.filter(Q(brand__slug=brand) | Q(brand__isnull=True))
        return mine

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


@extend_schema(responses=WavesSerializer)
class WavesView(APIView):
    """Each survey month's sample size, ratings and weighting efficiency."""

    def get(self, request):
        return cached_response(request, lambda: {"data": metrics.wave_bases()})


@extend_schema(parameters=[MetricFilterSerializer], responses=InsightsSerializer)
class InsightsView(APIView):
    """Significant changes, trends and segment strengths, written as sentences."""

    def get(self, request):
        filters, source = _filters(request.query_params)

        def compute():
            result, query_ms = _timed(lambda: insights(filters, source))
            meta = _plain_meta(result.pop("n"), result.pop("source"), query_ms, filters.weighted)
            return {**result, "meta": meta}

        return cached_response(request, compute)


@extend_schema(parameters=[VerbatimParams], responses=VerbatimsSerializer)
class VerbatimsView(APIView):
    """What people wrote about their car: themes, and the comments themselves.

    Searchable with Postgres full-text search; filtered like every chart.
    """

    def get(self, request):
        params = VerbatimParams(data=request.query_params)
        params.is_valid(raise_exception=True)
        filters, v = params.to_filters(), params.validated_data

        def compute():
            result, query_ms = _timed(
                lambda: verbatims(
                    filters, v.get("q", ""), v.get("theme"), v.get("sentiment"),
                    v["limit"], v["offset"],
                )
            )
            # Comments are counted unweighted, from the raw tables.
            return {**result, "meta": _plain_meta(result["total"], "raw", query_ms, False)}

        return cached_response(request, compute)


@extend_schema(
    parameters=[ShareTrendParams], responses=_envelope("ShareTrend", ShareTrendRowSerializer)
)
class ShareTrendView(MetricView):
    """Each month's share of respondents by brand driven or by fuel type."""

    params_class = ShareTrendParams

    def compute(self, params, filters, source):
        return metrics.share_trend(filters, params["by"])


@extend_schema(parameters=[SampleBalanceParams], responses=SampleBalanceSerializer)
class SampleBalanceView(APIView):
    """One month's sample against UK targets, before and after weighting."""

    def get(self, request):
        params = SampleBalanceParams(data=request.query_params)
        params.is_valid(raise_exception=True)
        month = params.validated_data.get("wave")
        wave = None
        if month:
            wave = Wave.objects.filter(month=month).first()
            if wave is None:
                raise NotFound(f"{month:%Y-%m} isn't a loaded survey month.")
        return cached_response(request, lambda: metrics.sample_balance(wave))


CURVE_SIZES = (50, 100, 200, 300, 500, 750, 1000, 1500, 2000, 3000, 5000, 10000)


@extend_schema(parameters=[SampleSizeParams], responses=SampleSizeSerializer)
class SampleSizeView(APIView):
    """Plan a survey: people needed to flag a change, and the smallest change n can flag."""

    def get(self, request):
        params = SampleSizeParams(data=request.query_params)
        params.is_valid(raise_exception=True)
        v = params.validated_data
        confidence, power = int(v["confidence"]), int(v["power"])
        efficiency = v.get("efficiency")
        if efficiency is None:
            months = metrics.wave_bases()
            efficiency = months[-1]["efficiency_pct"] if months and months[-1]["n"] else 100.0
        needed = stats.sample_size_for(v["p"], v["change"], confidence, power)
        return Response(
            {
                "needed": needed,
                "needed_weighted": stats.with_design_effect(needed, efficiency) if needed else None,
                "detectable": stats.detectable_change(v["p"], v["n"], confidence, power),
                "efficiency": efficiency,
                "curve": [
                    {"n": n, "detectable": stats.detectable_change(v["p"], n, confidence, power)}
                    for n in CURVE_SIZES
                ],
            }
        )


@extend_schema(responses=SystemSerializer)
class SystemView(APIView):
    """Database and table sizes, the last summary build, recent imports, cache counters.

    Never cached: it reports the cache itself.
    """

    def get(self, request):
        return Response(SystemSerializer(system_status()).data)
