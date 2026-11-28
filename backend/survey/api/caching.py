"""Cache dashboard answers until the data changes.

The same filter combination is asked for again and again (every visitor's
first dashboard is the same), and the answer only changes when new data is
loaded. So each answer is cached under a key made of:

* the data version: the newest SummaryBuild id, which every summary rebuild
  bumps. Old answers then simply stop being found; nothing has to be
  cleared, and it works across server processes.
* the path and the sorted query string, so `?a=1&b=2` and `?b=2&a=1` share
  an answer.

Answers don't depend on who asks, so the user isn't part of the key.

Django's cache defaults to memory inside each server process, enough for one
small server. Several servers would point CACHES at a shared Redis instead.
"""

from collections.abc import Callable
from urllib.parse import urlencode

from django.core.cache import cache
from rest_framework.response import Response

from ..models import SummaryBuild

TIMEOUT = 60 * 60  # an hour: a safety net, since a new data version replaces answers anyway


def data_version() -> int:
    return SummaryBuild.objects.values_list("id", flat=True).first() or 0


def cache_key(request) -> str:
    query = urlencode(sorted(request.query_params.lists()), doseq=True)
    return f"sukat:v{data_version()}:{request.path}?{query}"


def _mark(body: dict, hit: bool) -> None:
    """Set `cached` on every meta block in the answer (it may have several)."""
    for value in body.values():
        if isinstance(value, dict):
            if "query_ms" in value:
                value["cached"] = hit
            else:
                _mark(value, hit)


def cached_response(request, compute: Callable[[], dict]) -> Response:
    key = cache_key(request)
    body = cache.get(key)
    hit = body is not None
    if not hit:
        body = compute()
        cache.set(key, body, TIMEOUT)
    _mark(body, hit)
    response = Response(body)
    response["X-Cache"] = "HIT" if hit else "MISS"
    return response
