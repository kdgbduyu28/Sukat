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


def test_respondent_export_is_capped(client, monkeypatch):
    from survey.api import views

    monkeypatch.setattr(views, "EXPORT_LIMIT", 100)
    response = client.get("/api/respondents/export/")
    lines = b"".join(response.streaming_content).decode().strip().splitlines()
    assert len(lines) == 101
    assert response["X-Truncated"] == "true"
