from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("views", views.SavedViewViewSet, basename="saved-view")
router.register("annotations", views.AnnotationViewSet, basename="annotation")

urlpatterns = [
    path("me/", views.MeView.as_view(), name="me"),
    path("watchlist/", views.WatchlistView.as_view(), name="watchlist"),
    path("watchlist/<slug:slug>/", views.UnwatchView.as_view(), name="unwatch"),
    path("notifications/", views.NotificationsView.as_view(), name="notifications"),
    path("notifications/read/", views.NotificationsReadView.as_view(), name="notifications-read"),
    path("audience/", views.AudienceView.as_view(), name="audience"),
    path("auth/token/", views.TokenLoginView.as_view(), name="token"),
    path("auth/demo/", views.DemoLoginView.as_view(), name="demo-login"),
    path("system/", views.SystemView.as_view(), name="system"),
    path("health/", views.HealthView.as_view(), name="health"),
    path("meta/", views.MetaView.as_view(), name="meta"),
    path("metrics/brand-nps/", views.BrandNpsView.as_view(), name="brand-nps"),
    path("brands/<slug:slug>/", views.BrandPageView.as_view(), name="brand"),
    path("compare/", views.CompareView.as_view(), name="compare"),
    path("crosstab/", views.CrosstabView.as_view(), name="crosstab"),
    path("verbatims/", views.VerbatimsView.as_view(), name="verbatims"),
    path("insights/", views.InsightsView.as_view(), name="insights"),
    path("switching/", views.SwitchingView.as_view(), name="switching"),
    path("waves/", views.WavesView.as_view(), name="waves"),
    path("tools/sample-size/", views.SampleSizeView.as_view(), name="sample-size"),
    path("waves/sample/", views.SampleBalanceView.as_view(), name="sample-balance"),
    path("movers/", views.MoversView.as_view(), name="movers"),
    path("respondents/export/", views.RespondentExportView.as_view(), name="respondents-export"),
    path("metrics/nps-trend/", views.NpsTrendView.as_view(), name="nps-trend"),
    path("metrics/share-trend/", views.ShareTrendView.as_view(), name="share-trend"),
    path("metrics/funnel/", views.FunnelView.as_view(), name="funnel"),
    path("metrics/breakdown/", views.BreakdownView.as_view(), name="breakdown"),
    path("respondents/", views.RespondentListView.as_view(), name="respondents"),
    # The API description is public so the docs page loads before logging in.
    path("schema/", SpectacularAPIView.as_view(permission_classes=[AllowAny]), name="schema"),
    path(
        "docs/",
        SpectacularSwaggerView.as_view(url_name="schema", permission_classes=[AllowAny]),
        name="docs",
    ),
    *router.urls,
]
