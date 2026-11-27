"""Small cached-count helper used by admin navigation badges.

Counting a table on every admin page view is wasteful, so values are cached
for a short time. Badges are informational only; being up to a minute stale
is acceptable.
"""
from django.core.cache import cache

DEFAULT_TIMEOUT = 60


def cached_count(key, factory, timeout=DEFAULT_TIMEOUT):
    """Return ``factory()`` (an int) cached under ``eam:count:<key>``.

    ``factory`` is only called on a cache miss. Any database error results in
    ``None`` so a broken table can never take the whole admin down.
    """
    cache_key = f"eam:count:{key}"
    value = cache.get(cache_key)
    if value is not None:
        return value
    try:
        value = int(factory())
    except Exception:  # noqa: BLE001 - navigation must never raise
        return None
    cache.set(cache_key, value, timeout)
    return value
