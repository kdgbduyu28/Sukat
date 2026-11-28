import pytest
from django.contrib.auth import authenticate
from django.db.models import F, Sum
from rest_framework.authtoken.models import Token

from survey.choices import FuelType
from survey.models import Brand, BrandRating, Respondent, Wave
from survey.seed import WAVES, seed_database


@pytest.fixture
def seeded(db):
    seed_database(respondents=2000, seed=1)


def test_counts(seeded):
    assert Respondent.objects.count() == 2000
    assert BrandRating.objects.count() == 20000
    assert Wave.objects.count() == 24
    assert Brand.objects.count() == 20


def test_waves_span_two_years():
    assert WAVES[0].isoformat() == "2024-12-01"
    assert WAVES[-1].isoformat() == "2026-11-01"


def test_funnel_order(seeded):
    assert not BrandRating.objects.filter(preferred=True, considered=False).exists()
    assert not BrandRating.objects.filter(considered=True, aware=False).exists()


def test_current_brand_is_rated(seeded):
    rated_own = BrandRating.objects.filter(
        rated_brand=F("respondent__current_brand"), aware=True
    ).count()
    assert rated_own == 2000


def test_ev_share_rises(seeded):
    def ev_share(waves):
        qs = Respondent.objects.filter(wave__month__in=waves)
        return qs.filter(fuel_type=FuelType.ELECTRIC).count() / qs.count()

    assert ev_share(WAVES[-6:]) > ev_share(WAVES[:6])


def test_deterministic(db):
    seed_database(respondents=300, seed=1)
    first = Respondent.objects.aggregate(total=Sum("nps"))["total"]
    seed_database(respondents=300, seed=1)
    second = Respondent.objects.aggregate(total=Sum("nps"))["total"]
    assert first == second


def test_demo_user_has_token(seeded):
    user = authenticate(username="demo", password="sukat-demo")
    assert user is not None
    assert Token.objects.filter(user=user).exists()


def test_brands_appeal_to_different_people(seeded):
    # Lumen is built to appeal to EV drivers: far more of its owners drive electric.
    lumen = Respondent.objects.filter(current_brand__slug="lumen")
    everyone = Respondent.objects.all()
    lumen_ev = lumen.filter(fuel_type=FuelType.ELECTRIC).count() / lumen.count()
    all_ev = everyone.filter(fuel_type=FuelType.ELECTRIC).count() / everyone.count()
    assert lumen_ev > 2 * all_ev
