"""Redis cache layer."""

import redis


class Cache:
    """Wraps a Redis client for caching note bodies."""

    def __init__(self, url: str, ttl_seconds: int):
        self.client = redis.Redis.from_url(url)
        self.ttl = ttl_seconds

    def get(self, key: str) -> str | None:
        # FAILURE MODE: if Redis is down this raises and the request 500s,
        # because callers do not currently catch ConnectionError.
        value = self.client.get(key)
        return value.decode("utf-8") if value else None

    def set(self, key: str, value: str) -> None:
        self.client.setex(key, self.ttl, value)
