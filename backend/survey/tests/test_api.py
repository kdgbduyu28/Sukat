from urllib.parse import urlencode

import pytest
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from survey.seed import DEMO_PASSWORD, DEMO_USERNAME
from survey.tests.conftest import SESSION_RESPONDENTS

pytestmark = pytest.mark.django_db


@pytest.fixture
def anon():
    return APIClient()


@pytest.fixture
def client():
    api = APIClient()
    token = Token.objects.get(user__username=DEMO_USERNAME)
    api.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return api


def test_requires_auth(anon):
    assert anon.get("/api/meta/").status_code == 401


def test_token_login(anon):
    response = anon.post(
        "/api/auth/token/", {"username": DEMO_USERNAME, "password": DEMO_PASSWORD}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["token"]


def test_meta_lists_options(client):
    body = client.get("/api/meta/").json()
    assert len(body["brands"]) == 20
    assert body["waves"][0] == "2024-12"
    assert len(body["waves"]) == 24
    assert {"value": "london", "label": "London"} in body["regions"]
    assert set(body) == {"brands", "waves", "age_bands", "genders", "regions", "fuel_types"}


def test_funnel_envelope(client):
    response = client.get("/api/metrics/funnel/")
    assert response.status_code == 200
    meta = response.json()["meta"]
    assert meta["source"] == "summary"
    assert meta["n"] == SESSION_RESPONDENTS
    assert meta["low_base"] is False
    assert meta["query_ms"] >= 0


def test_nps_trend_and_breakdown_respond(client):
    trend = client.get("/api/metrics/nps-trend/?brands=velora,arden")
    assert trend.status_code == 200
    assert {row["brand"] for row in trend.json()["data"]} == {"velora", "arden"}
    split = client.get("/api/metrics/breakdown/?metric=consideration&by=region&brand=velora")
    assert split.status_code == 200
    assert len(split.json()["data"]) == 12


def test_low_base_flag(client):
    narrow = "age_band=18-24&region=northern_ireland&fuel_type=electric"
    meta = client.get(f"/api/metrics/funnel/?{narrow}").json()["meta"]
    assert meta["n"] < 50
    assert meta["low_base"] is True


@pytest.mark.parametrize(
    "query, field",
    [
        ("wave_from=2025-13", "wave_from"),
        ("current_brand=nope", "current_brand"),
        ("region=atlantis", "region"),
        ("source=fastest", "source"),
    ],
)
def test_bad_filter_params(client, query, field):
    response = client.get(f"/api/metrics/funnel/?{query}")
    assert response.status_code == 400
    assert field in response.json()


@pytest.mark.parametrize(
    "query, field",
    [
        ("metric=speed&by=region", "metric"),
        ("metric=nps&by=shoe_size", "by"),
        ("metric=consideration&by=region", "brand"),
    ],
)
def test_bad_breakdown_params(client, query, field):
    response = client.get(f"/api/metrics/breakdown/?{query}")
    assert response.status_code == 400
    assert field in response.json()


def test_wave_order(client):
    response = client.get("/api/metrics/funnel/?wave_from=2026-01&wave_to=2025-01")
    assert response.status_code == 400
    assert "wave_to" in response.json()


def test_messy_list(client):
    messy = client.get("/api/metrics/funnel/?fuel_type=petrol, electric,,petrol")
    clean = client.get("/api/metrics/funnel/?fuel_type=petrol,electric")
    assert messy.status_code == 200
    assert messy.json()["meta"]["n"] == clean.json()["meta"]["n"]


def test_source_summary_unavailable(client):
    response = client.get("/api/metrics/funnel/?current_brand=velora&source=summary")
    assert response.status_code == 400
    assert "source" in response.json()


def test_forced_raw_source(client):
    meta = client.get("/api/metrics/funnel/?source=raw").json()["meta"]
    assert meta["source"] == "raw"


def test_respondents_cursor(client):
    first = client.get("/api/respondents/?region=london").json()
    assert len(first["results"]) == 25
    assert first["next"]
    assert {row["region"] for row in first["results"]} == {"london"}
    second = client.get(first["next"]).json()
    first_ids = {row["id"] for row in first["results"]}
    assert first_ids.isdisjoint({row["id"] for row in second["results"]})
    assert set(first["results"][0]) == {
        "id", "wave", "age_band", "gender", "region", "fuel_type", "current_brand", "nps",
        "satisfaction",
    }


def test_schema_is_public(anon):
    assert anon.get("/api/schema/").status_code == 200


def test_token_login_works_with_an_admin_session_cookie(anon):
    # Logging into /admin/ leaves a session cookie that the dashboard's login
    # request also carries; signing in must still work (review finding #2).
    from django.contrib.auth import get_user_model

    admin = get_user_model().objects.create_superuser("boss", password="pw-12345")
    csrf_client = APIClient(enforce_csrf_checks=True)
    csrf_client.force_login(admin)
    response = csrf_client.post(
        "/api/auth/token/", {"username": DEMO_USERNAME, "password": DEMO_PASSWORD}, format="json"
    )
    assert response.status_code == 200


@pytest.mark.parametrize("position", ["abc", "1.5"])
def test_tampered_cursor_is_404_not_500(client, position):
    import base64
    from urllib.parse import quote

    cursor = base64.b64encode(f"p={position}".encode()).decode()
    response = client.get(f"/api/respondents/?cursor={quote(cursor)}")
    assert response.status_code == 404


# --- v2 -------------------------------------------------------------------------


def test_demo_login_needs_no_password(anon):
    response = anon.post("/api/auth/demo/")
    assert response.status_code == 200
    anon.credentials(HTTP_AUTHORIZATION=f"Token {response.json()['token']}")
    assert anon.get("/api/meta/").status_code == 200


def test_demo_login_is_rate_limited(anon):
    codes = [anon.post("/api/auth/demo/").status_code for _ in range(21)]
    assert codes[:20] == [200] * 20
    assert codes[20] == 429


def test_demo_user_cannot_use_admin(client):
    anon = APIClient()
    anon.post("/api/auth/demo/")
    # The demo account isn't staff, so the admin login refuses it.
    anon.login(username=DEMO_USERNAME, password=DEMO_PASSWORD)
    assert anon.get("/admin/").status_code == 302


def test_health_never_touches_the_database(anon, django_assert_num_queries):
    with django_assert_num_queries(0):
        response = anon.get("/api/health/")
    assert response.json() == {"ok": True}


def test_trend_rows_carry_change(client):
    rows = client.get("/api/metrics/nps-trend/?brands=arden").json()["data"]
    assert {"change", "significant", "vs_wave"} <= set(rows[1])
    assert rows[1]["vs_wave"] == rows[0]["wave"]


def test_brand_nps_endpoint(client):
    body = client.get("/api/metrics/brand-nps/?region=london").json()
    assert len(body["data"]) == 20
    assert body["meta"]["source"] == "summary"


def test_brand_page(client):
    body = client.get("/api/brands/velora/?gender=female").json()
    assert body["brand"] == {"slug": "velora", "name": "Velora"}
    assert len(body["funnel_trend"]["data"]) == 24
    assert body["nps_trend"]["meta"]["source"] == "summary"
    assert {row["dimension"] for row in body["profile"]["data"]} == {
        "age_band", "gender", "region", "fuel_type",
    }
    assert 1 <= body["rank"]["consideration"] <= body["rank"]["of"] == 20


def test_brand_page_unknown_brand_is_404(client):
    assert client.get("/api/brands/not-a-brand/").status_code == 404


def test_brand_page_bad_filter_is_400(client):
    response = client.get("/api/brands/velora/?age_band=nonsense")
    assert response.status_code == 400
    assert "age_band" in response.json()


def test_compare(client):
    # Each group is its own query string, encoded like the browser does ("+" → %2B).
    groups = {"a": urlencode({"age_band": "18-24,25-34"}), "b": urlencode({"age_band": "65+"})}
    response = client.get("/api/compare/", groups)
    assert response.status_code == 200
    body = response.json()
    assert len(body["data"]) == 20
    assert body["meta"]["a"]["n"] > 0 and body["meta"]["b"]["n"] > 0


def test_compare_empty_groups_are_everyone(client):
    body = client.get("/api/compare/").json()
    assert body["meta"]["a"]["n"] == body["meta"]["b"]["n"] == SESSION_RESPONDENTS
    assert not any(row["consider_significant"] for row in body["data"])


def test_compare_bad_group_filter_names_the_group(client):
    response = client.get("/api/compare/", {"a": "age_band=nonsense"})
    assert response.status_code == 400
    assert "age_band" in response.json()["a"]


def test_respondent_export_csv(client):
    response = client.get("/api/respondents/export/?fuel_type=electric")
    assert response.status_code == 200
    assert response["Content-Type"] == "text/csv"
    lines = b"".join(response.streaming_content).decode().strip().splitlines()
    assert lines[0].startswith("id,wave,age")
    assert len(lines) - 1 == int(response["X-Total-Count"])
    assert response["X-Truncated"] == "false"
    assert all(",Electric," in line for line in lines[1:])


def test_respondent_export_answers_a_browser_asking_for_csv(client):
    response = client.get("/api/respondents/export/", HTTP_ACCEPT="text/csv")
    assert response.status_code == 200
    assert response["Content-Type"] == "text/csv"
    bad = client.get("/api/respondents/export/?age_band=nonsense", HTTP_ACCEPT="text/csv")
    assert bad.status_code == 400
    assert "age_band" in bad.json()


def test_respondent_export_is_capped(client, monkeypatch):
    from survey.api import views

    monkeypatch.setattr(views, "EXPORT_LIMIT", 100)
    response = client.get("/api/respondents/export/")
    lines = b"".join(response.streaming_content).decode().strip().splitlines()
    assert len(lines) == 101
    assert response["X-Truncated"] == "true"


# --- v3: visitor accounts, saved views, caching, weighting ----------------------


def _visitor():
    api = APIClient()
    token = api.post("/api/auth/demo/").json()["token"]
    api.credentials(HTTP_AUTHORIZATION=f"Token {token}")
    return api


def test_each_demo_sign_in_is_its_own_account():
    first, second = _visitor().get("/api/me/").json(), _visitor().get("/api/me/").json()
    assert first["username"] != second["username"]
    assert first["visitor"] and first["expires_at"]


def test_expired_visitors_are_deleted_on_next_sign_in():
    from datetime import timedelta

    from django.contrib.auth import get_user_model
    from django.utils import timezone

    users = get_user_model().objects
    old = users.create_user("visitor-old")
    users.filter(pk=old.pk).update(date_joined=timezone.now() - timedelta(hours=25))
    APIClient().post("/api/auth/demo/")
    assert not users.filter(username="visitor-old").exists()


def test_shared_demo_account_is_not_a_visitor(client):
    assert client.get("/api/me/").json() == {
        "username": DEMO_USERNAME, "visitor": False, "expires_at": None,
    }


def test_saved_views_crud_and_privacy():
    me, someone = _visitor(), _visitor()
    created = me.post(
        "/api/views/", {"name": "EV drivers", "path": "/", "query": "?fuel_type=electric"},
        format="json",
    )
    assert created.status_code == 201
    view = created.json()
    assert view["query"] == "fuel_type=electric"
    assert [v["name"] for v in me.get("/api/views/").json()] == ["EV drivers"]

    # Someone else can't see, rename or delete it.
    assert someone.get("/api/views/").json() == []
    assert someone.get(f"/api/views/{view['id']}/").status_code == 404
    assert someone.delete(f"/api/views/{view['id']}/").status_code == 404

    renamed = me.patch(f"/api/views/{view['id']}/", {"name": "Electric"}, format="json")
    assert renamed.json()["name"] == "Electric"
    assert me.delete(f"/api/views/{view['id']}/").status_code == 204
    assert me.get("/api/views/").json() == []


def test_saved_view_validation():
    me = _visitor()
    me.post("/api/views/", {"name": "A", "path": "/compare"}, format="json")
    clash = me.post("/api/views/", {"name": "A", "path": "/"}, format="json")
    assert clash.status_code == 400 and "name" in clash.json()
    elsewhere = me.post("/api/views/", {"name": "B", "path": "https://evil.example"}, format="json")
    assert elsewhere.status_code == 400 and "path" in elsewhere.json()
    ok = me.post("/api/views/", {"name": "C", "path": "/brands/velora"}, format="json")
    assert ok.status_code == 201


def test_saved_view_limit(monkeypatch):
    from survey.models import SavedView

    monkeypatch.setattr(SavedView, "MAX_PER_USER", 2)
    me = _visitor()
    for name in ("one", "two"):
        assert me.post("/api/views/", {"name": name, "path": "/"}, format="json").status_code == 201
    assert me.post("/api/views/", {"name": "three", "path": "/"}, format="json").status_code == 400


def test_metric_answers_are_cached_until_the_data_changes(client):
    from survey.summaries import rebuild_summaries

    first = client.get("/api/metrics/funnel/?region=london")
    second = client.get("/api/metrics/funnel/?region=london")
    assert (first["X-Cache"], second["X-Cache"]) == ("MISS", "HIT")
    assert second.json()["meta"]["cached"] is True
    assert second.json()["data"] == first.json()["data"]
    # Same question with parameters in another order: the same cache entry.
    assert client.get("/api/metrics/funnel/?source=auto&region=london")["X-Cache"] == "MISS"
    assert client.get("/api/metrics/funnel/?region=london&source=auto")["X-Cache"] == "HIT"
    rebuild_summaries()  # new data version
    assert client.get("/api/metrics/funnel/?region=london")["X-Cache"] == "MISS"


def test_weighted_meta_and_values_differ(client):
    plain = client.get("/api/metrics/funnel/").json()
    weighted = client.get("/api/metrics/funnel/?weighted=true").json()
    assert weighted["meta"]["weighted"] is True and plain["meta"]["weighted"] is False
    # Same people, so the same base size, but weighting moves the percentages.
    assert weighted["meta"]["n"] == plain["meta"]["n"]
    assert weighted["data"] != plain["data"]


def test_weighted_compare(client):
    body = client.get(
        "/api/compare/", {"a": "age_band=18-24", "b": "age_band=65%2B", "weighted": "true"}
    ).json()
    assert body["meta"]["a"]["weighted"] is True


def test_crosstab_endpoint(client):
    response = client.get(
        "/api/crosstab/?rows=age_band&cols=gender&metric=consideration&brand=brisa"
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["cells"]) == 6 * 3
    assert body["meta"]["n"] == body["total"]["n"]


@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("rows=region&cols=region&metric=nps", "cols"),
        ("rows=region&cols=gender&metric=aware", "brand"),
        ("rows=wave&cols=gender&metric=nps", "rows"),
    ],
)
def test_crosstab_bad_params(client, query, field):
    response = client.get(f"/api/crosstab/?{query}")
    assert response.status_code == 400
    assert field in response.json()


def test_movers_endpoint(client):
    body = client.get("/api/movers/").json()
    assert body["latest"] == "2026-11" and len(body["data"]) == 20


def test_brand_page_has_owners(client):
    owners = client.get("/api/brands/arden/").json()["owners"]["data"]
    assert [row["group"] for row in owners] == ["drivers", "market"]


# --- v5: watchlist, alerts, audience ---------------------------------------------


def test_watch_and_unwatch():
    me = _visitor()
    assert me.get("/api/watchlist/").json() == {"brands": []}
    assert me.post("/api/watchlist/", {"brand": "velora"}, format="json").status_code == 201
    me.post("/api/watchlist/", {"brand": "velora"}, format="json")  # twice is fine
    assert me.get("/api/watchlist/").json() == {"brands": ["velora"]}
    assert me.delete("/api/watchlist/velora/").json() == {"brands": []}
    assert me.post("/api/watchlist/", {"brand": "nope"}, format="json").status_code == 400


def test_watching_checks_the_latest_month(monkeypatch):
    from survey import alerts

    monkeypatch.setattr(
        alerts, "_significant_changes", lambda wave: [("velora", "consideration", -9.8, 23.4)]
    )
    me, other = _visitor(), _visitor()
    me.post("/api/watchlist/", {"brand": "velora"}, format="json")
    body = me.get("/api/notifications/").json()
    assert body["unread"] == 1
    alert = body["items"][0]
    assert (alert["brand"], alert["kind"], alert["change"]) == ("velora", "consideration", -9.8)
    assert alert["wave"] == "2026-11"
    # Only the watcher hears about it, and only once.
    assert other.get("/api/notifications/").json()["unread"] == 0
    me.post("/api/watchlist/", {"brand": "velora"}, format="json")
    assert me.get("/api/notifications/").json()["unread"] == 1
    assert me.post("/api/notifications/read/").json()["unread"] == 0


def test_import_alerts_watchers(monkeypatch):
    import io
    from datetime import date

    from django.contrib.auth import get_user_model
    from django.core.management import call_command

    from survey import alerts
    from survey.importer import import_wave
    from survey.models import Brand, Notification, WatchedBrand

    owner = get_user_model().objects.create_user("watcher")
    WatchedBrand.objects.create(owner=owner, brand=Brand.objects.get(slug="arden"))
    monkeypatch.setattr(
        alerts, "_significant_changes", lambda wave: [("arden", "nps", 5.0, 12.0)]
    )
    out = io.StringIO()
    call_command("sample_wave_csv", month="2026-12", respondents=60, stdout=out)
    job = import_wave(date(2026, 12, 1), out.getvalue().encode(), "wave.csv")
    assert job.status == "done", job.errors
    alert = Notification.objects.get(owner=owner)
    assert alert.wave.label == "2026-12" and alert.kind == "nps"


def test_audience(client):
    everyone = client.get("/api/audience/").json()
    assert everyone["share_pct"] == 100.0
    assert everyone["people"] == everyone["population"]
    london = client.get("/api/audience/?region=london").json()
    assert 0 < london["share_pct"] < 100
    assert london["n"] < everyone["n"]


def test_switching_endpoint(client):
    body = client.get("/api/switching/").json()
    assert body["cells"] and body["meta"]["source"] == "summary"
    assert client.get("/api/switching/?region=london").json()["meta"]["source"] == "raw"
    assert body["meta"]["n"] == SESSION_RESPONDENTS
    assert client.get("/api/switching/?weighted=true").status_code == 200


def test_waves_endpoint(client):
    rows = client.get("/api/waves/").json()["data"]
    assert rows[-1]["wave"] == "2026-11"
    assert {"n", "ratings", "effective_base", "efficiency_pct"} <= rows[0].keys()


def test_annotations_crud_and_privacy():
    me, other = _visitor(), _visitor()
    made = me.post(
        "/api/annotations/", {"brand": "velora", "wave": "2026-03", "text": " Price rise "},
        format="json",
    )
    assert made.status_code == 201
    note = made.json()
    assert (note["brand"], note["wave"], note["text"]) == ("velora", "2026-03", "Price rise")
    market = me.post("/api/annotations/", {"wave": "2026-04", "text": "Fuel duty cut"},
                     format="json").json()
    assert market["brand"] is None

    # A brand page sees its own notes and market-wide ones, not other brands'.
    me.post("/api/annotations/", {"brand": "lumen", "wave": "2026-03", "text": "Ad"},
            format="json")
    listed = me.get("/api/annotations/?brand=velora").json()
    assert [n["text"] for n in listed] == ["Price rise", "Fuel duty cut"]

    assert other.get("/api/annotations/").json() == []
    assert other.delete(f"/api/annotations/{note['id']}/").status_code == 404
    edited = me.patch(f"/api/annotations/{note['id']}/", {"text": "Price rise (5%)"},
                      format="json")
    assert edited.json()["text"] == "Price rise (5%)"
    assert me.delete(f"/api/annotations/{note['id']}/").status_code == 204


@pytest.mark.parametrize(
    "payload, field",
    [
        ({"wave": "2019-01", "text": "x"}, "wave"),
        ({"wave": "March", "text": "x"}, "wave"),
        ({"wave": "2026-03", "text": "  "}, "text"),
        ({"wave": "2026-03", "text": "x" * 141}, "text"),
        ({"brand": "nope", "wave": "2026-03", "text": "x"}, "brand"),
    ],
)
def test_annotation_validation(payload, field):
    response = _visitor().post("/api/annotations/", payload, format="json")
    assert response.status_code == 400
    assert field in response.json()


def test_insights_endpoint(client):
    body = client.get("/api/insights/").json()
    assert body["items"] and body["meta"]["n"] == SESSION_RESPONDENTS
    assert all(item["text"].endswith(".") for item in body["items"])
    assert client.get("/api/insights/?region=nowhere").status_code == 400


def test_verbatims_endpoint(client):
    body = client.get("/api/verbatims/?q=dealer&sentiment=detractor&limit=5").json()
    assert len(body["items"]) <= 5 and body["meta"]["source"] == "raw"
    assert all(item["nps"] <= 6 for item in body["items"])
    assert client.get("/api/verbatims/?theme=weather").status_code == 400
    assert client.get("/api/verbatims/?limit=500").status_code == 400


def test_share_trend_and_sample_endpoints(client):
    body = client.get("/api/metrics/share-trend/?by=current_brand&weighted=true").json()
    assert body["data"] and body["meta"]["weighted"] is True
    assert client.get("/api/metrics/share-trend/").status_code == 400  # by is required
    assert client.get("/api/waves/sample/").json()["wave"] == "2026-11"
    assert client.get("/api/waves/sample/?wave=2019-01").status_code == 404


def test_etag_gives_304_until_the_data_changes(client):
    from survey.summaries import rebuild_summaries

    first = client.get("/api/metrics/funnel/?region=london")
    etag = first["ETag"]
    assert etag.startswith('W/"') and "no-cache" in first["Cache-Control"]
    again = client.get("/api/metrics/funnel/?region=london", HTTP_IF_NONE_MATCH=etag)
    assert again.status_code == 304 and not again.content
    # Another question has another tag.
    other = client.get("/api/metrics/funnel/?region=wales", HTTP_IF_NONE_MATCH=etag)
    assert other.status_code == 200
    # New data → new data version → the old tag no longer matches.
    rebuild_summaries()
    fresh = client.get("/api/metrics/funnel/?region=london", HTTP_IF_NONE_MATCH=etag)
    assert fresh.status_code == 200 and fresh["ETag"] != etag


def test_confidence_param(client):
    assert client.get("/api/metrics/nps-trend/?confidence=99").status_code == 200
    assert client.get("/api/metrics/nps-trend/?confidence=80").status_code == 400
    assert client.get("/api/compare/?confidence=90").status_code == 200
    assert client.get("/api/compare/?confidence=50").status_code == 400


def test_sample_size_tool(client):
    body = client.get("/api/tools/sample-size/?p=50&change=5&n=1570&efficiency=80").json()
    assert body["needed"] == 1570 and body["needed_weighted"] == 1963
    assert abs(body["detectable"] - 5) <= 0.1
    sizes = [point["n"] for point in body["curve"]]
    assert sizes == sorted(sizes)
    detectable = [point["detectable"] for point in body["curve"]]
    assert detectable == sorted(detectable, reverse=True)  # more people, smaller changes
    assert 0 < client.get("/api/tools/sample-size/").json()["efficiency"] <= 100
    assert client.get("/api/tools/sample-size/?p=0").status_code == 400
    assert client.get("/api/tools/sample-size/?power=50").status_code == 400


def test_server_timing_and_cache_counters(client):
    from survey.api import caching

    caching.COUNTS.clear()
    first = client.get("/api/metrics/funnel/?region=scotland")
    assert 'cache;desc="miss"' in first["Server-Timing"] and "app;dur=" in first["Server-Timing"]
    second = client.get("/api/metrics/funnel/?region=scotland")
    assert 'cache;desc="hit"' in second["Server-Timing"]
    assert caching.stats() == {"hits": 1, "misses": 1, "not_modified": 0, "hit_rate_pct": 50.0}


def test_system_status(client):
    body = client.get("/api/system/").json()
    assert body["data"]["respondents"] == SESSION_RESPONDENTS
    assert body["data"]["latest_wave"] == "2026-11"
    tables = {t["table"]: t for t in body["tables"]}
    assert tables["survey_respondent"]["size_bytes"] > 0
    assert body["summaries"]["version"] > 0
    assert body["database"]["engine"] == "PostgreSQL"
