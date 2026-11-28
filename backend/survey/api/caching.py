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

The same key also makes an HTTP ETag. A browser that already holds an
answer sends it back as If-None-Match, and gets "304 Not Modified" with no
body when the data hasn't changed: no metric runs, nothing is re-sent.
`Cache-Control: no-cache` tells the browser to keep answers but check
before each use, and `private` keeps shared proxies from storing them
(they were fetched with someone's token).

Django's cache defaults to memory inside each server process, enough for one
small server. Several servers would point CACHES at a shared Redis instead.
"""

import hashlib
import time
from collections import Counter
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


# How answers were served since this server process started: "hit" (from the
# cache), "miss" (computed) and "not_modified" (304, nothing sent). Per
# process and in memory: good enough for a status page, reset on restart.
COUNTS: Counter[str] = Counter()


def stats() -> dict:
    served = sum(COUNTS.values())
    return {
        "hits": COUNTS["hit"],
        "misses": COUNTS["miss"],
        "not_modified": COUNTS["not_modified"],
        "hit_rate_pct": round(100 * (served - COUNTS["miss"]) / served, 1) if served else None,
    }


def _server_timing(response, outcome: str, started: float) -> None:
    """Server-Timing: the browser's devtools show it next to the request."""
    total = (time.perf_counter() - started) * 1000
    response["Server-Timing"] = f'app;dur={total:.1f}, cache;desc="{outcome}"'


def etag_for(key: str) -> str:
    # Weak: the body differs in timing and "cached" between answers, not in data.
    return f'W/"{hashlib.sha256(key.encode()).hexdigest()[:20]}"'


def _matches(request, etag: str) -> bool:
    sent = request.headers.get("If-None-Match", "")
    return any(tag.strip() in (etag, etag[2:], "*") for tag in sent.split(",") if tag.strip())


def cached_response(request, compute: Callable[[], dict]) -> Response:
    started = time.perf_counter()
    key = cache_key(request)
    etag = etag_for(key)
    if _matches(request, etag):
        COUNTS["not_modified"] += 1
        response = Response(status=304)
        response["ETag"] = etag
        response["Cache-Control"] = "private, no-cache"
        response["X-Cache"] = "NOT-MODIFIED"
        _server_timing(response, "not-modified", started)
        return response
    body = cache.get(key)
    hit = body is not None
    if not hit:
        body = compute()
        cache.set(key, body, TIMEOUT)
    COUNTS["hit" if hit else "miss"] += 1
    _mark(body, hit)
    response = Response(body)
    response["X-Cache"] = "HIT" if hit else "MISS"
    response["ETag"] = etag
    response["Cache-Control"] = "private, no-cache"
    _server_timing(response, "hit" if hit else "miss", started)
    return response
