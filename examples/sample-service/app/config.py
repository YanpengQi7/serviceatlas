"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass


@dataclass
class Settings:
    database_url: str
    redis_url: str
    queue_url: str
    auth_token: str
    port: int
    cache_ttl_seconds: int


def load_settings() -> Settings:
    # NOTE: auth_token has no default — startup fails loudly if it is missing.
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "postgres://localhost:5432/sample"),
        redis_url=os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        queue_url=os.environ.get("QUEUE_URL", "amqp://localhost:5672"),
        auth_token=os.environ["AUTH_TOKEN"],
        port=int(os.environ.get("PORT", "8080")),
        cache_ttl_seconds=int(os.environ.get("CACHE_TTL", "300")),
    )
