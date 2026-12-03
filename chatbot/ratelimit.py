from django.core.cache import cache


def allow_request(key, limit, window=60):
    """Fixed-window rate limiter backed by Django's cache. Returns True if the request is allowed."""
    cache_key = f"ratelimit:{key}"
    if cache.add(cache_key, 1, timeout=window):
        return True
    try:
        return cache.incr(cache_key) <= limit
    except ValueError:  # key expired between add() and incr()
        cache.set(cache_key, 1, timeout=window)
        return True
