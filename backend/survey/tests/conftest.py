import pytest

from survey.seed import seed_database

SESSION_RESPONDENTS = 2000


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """Seed the test database once per test run.

    Tests that need different data re-seed inside their own transaction, which
    pytest-django rolls back afterwards, so this shared dataset comes back.
    """
    with django_db_blocker.unblock():
        seed_database(respondents=SESSION_RESPONDENTS, seed=7)


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    """Rate-limit counters live in the cache; start every test with none."""
    from django.core.cache import cache

    cache.clear()
