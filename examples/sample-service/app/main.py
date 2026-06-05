"""Application entry point and API routes."""

import uuid

from fastapi import Depends, FastAPI, HTTPException

from app.auth import require_token
from app.cache import Cache
from app.config import load_settings
from app.db import Database
from app.queue import QueueProducer
from app.telemetry import logger, note_read_latency_seconds, notes_requests_total

settings = load_settings()
db = Database(settings.database_url)
cache = Cache(settings.redis_url, settings.cache_ttl_seconds)
producer = QueueProducer(settings.queue_url)

app = FastAPI(title="Sample Service")
auth = require_token(settings.auth_token)


@app.get("/health")
def health() -> dict:
    """Liveness + dependency health check."""
    return {"status": "ok", "db": db.health()}


@app.get("/notes/{note_id}")
@note_read_latency_seconds.time()
def get_note(note_id: str) -> dict:
    """Fetch a note, using Redis as a read-through cache."""
    cached = cache.get(note_id)
    if cached is not None:
        notes_requests_total.labels("GET", "cache_hit").inc()
        return {"id": note_id, "body": cached, "cached": True}

    note = db.get_note(note_id)
    if note is None:
        notes_requests_total.labels("GET", "not_found").inc()
        raise HTTPException(status_code=404, detail="Note not found")
    cache.set(note_id, note["body"])
    logger.info("note read from db id=%s", note_id)
    notes_requests_total.labels("GET", "db_hit").inc()
    return {**note, "cached": False}


@app.post("/notes")
def create_note(body: str, _: None = Depends(auth)) -> dict:
    """Create a note (requires auth) and publish a creation event."""
    note_id = uuid.uuid4().hex
    note = db.create_note(note_id, body)
    producer.publish({"type": "note.created", "id": note_id})
    return note
