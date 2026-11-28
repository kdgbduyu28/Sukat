"""Alerts for watched brands.

When a month is loaded, every brand that moved significantly since the
month before (see metrics.movers) becomes a notification for each person
watching it. Watching a brand also checks its latest month straight away,
so a new watcher isn't left waiting for next month's data.

Alerts use everyone (no filters) and unweighted counts: the headline numbers.
"""

from __future__ import annotations

from django.db import transaction

from . import metrics
from .models import Brand, Notification, WatchedBrand, Wave


def _significant_changes(wave: Wave) -> list[tuple[str, str, float, float | None]]:
    """(brand slug, kind, change, new value) for every real move in `wave`."""
    result = metrics.movers(metrics.MetricFilters(wave_to=wave.month))
    if result["latest"] != wave.label:
        return []  # no month before this one to compare with
    changes = []
    for row in result["data"]:
        if row["consider_significant"]:
            changes.append((row["brand"], "consideration", row["consider_diff"],
                            row["a"]["considered_pct"]))
        if row["nps_significant"] and row["nps_diff"] is not None:
            changes.append((row["brand"], "nps", row["nps_diff"], row["a"]["nps"]))
    return changes


@transaction.atomic
def notify_watchers(wave: Wave, owner=None) -> int:
    """Create notifications for `wave` (for one owner, or everyone). Returns how many."""
    changes = _significant_changes(wave)
    if not changes:
        return 0
    brands = dict(Brand.objects.values_list("slug", "id"))
    watches = WatchedBrand.objects.filter(brand__slug__in={c[0] for c in changes})
    if owner is not None:
        watches = watches.filter(owner=owner)
    watchers: dict[int, list[int]] = {}
    for brand_id, owner_id in watches.values_list("brand_id", "owner_id"):
        watchers.setdefault(brand_id, []).append(owner_id)

    alerts = [
        Notification(owner_id=owner_id, brand_id=brands[slug], wave=wave, kind=kind,
                     change=change, value=value)
        for slug, kind, change, value in changes
        for owner_id in watchers.get(brands[slug], [])
    ]
    # ignore_conflicts: re-running for the same month never duplicates an alert.
    return len(Notification.objects.bulk_create(alerts, ignore_conflicts=True))


def check_latest_for(owner, brand: Brand) -> int:
    """A new watcher hears about the brand's latest month at once."""
    latest = Wave.objects.order_by("-month").first()
    if latest is None:
        return 0
    return notify_watchers(latest, owner=owner)


def on_wave_loaded(sender, wave, **kwargs):
    notify_watchers(wave)
