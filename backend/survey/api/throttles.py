"""Rate limits for a public demo.

DRF's built-in user throttle counts requests per signed-in user, but every
visitor to the live demo signs in as the same demo user, so one busy visitor
would use up everyone's allowance. These count per IP address instead.

Counts live in Django's cache. The default cache is in-process memory, which
is fine for a single server; several servers would share a Redis cache.
"""

from rest_framework.throttling import SimpleRateThrottle


class IPRateThrottle(SimpleRateThrottle):
    """Every API request: 300 a minute per IP (settings: DEFAULT_THROTTLE_RATES)."""

    scope = "ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class DemoLoginThrottle(IPRateThrottle):
    """Demo sign-ins: 20 a minute per IP."""

    scope = "demo"
