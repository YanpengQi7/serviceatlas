# Service Overview

<!-- SERVICEATLAS:START generated -->
## Summary

A small FastAPI "notes" service backed by PostgreSQL, with a Redis read-through
cache and a RabbitMQ event pipeline. Writes publish a `note.created` event that a
separate background worker consumes and forwards to an external notification API.

## Critical User Flows

- **Read a note** — `GET /notes/{id}` checks Redis, falls back to PostgreSQL on a
  miss, then warms the cache `[S1]`.
- **Create a note** — `POST /notes` requires a bearer token, writes to PostgreSQL,
  and publishes a `note.created` event `[S1]`.
- **Event fan-out** — the worker consumes `note_events` and calls the external
  notification API `[S2]`.

## Entry Points

| Entry point | Type | Auth | Source |
|-------------|------|------|--------|
| `GET /health` | HTTP | none | `[S1]` |
| `GET /notes/{id}` | HTTP | none | `[S1]` |
| `POST /notes` | HTTP | Bearer token `[S3]` | `[S1]` |
| `note_events` consumer | Worker | n/a | `[S2]` |

## Open Questions

- No graceful shutdown / connection lifecycle is visible; clients are created at
  import time `[S1]`. (Uncertain — not evident in sources.)

## Source References
- `[S1] app/main.py:L1-L48`
- `[S2] app/worker.py:L1-L35`
- `[S3] app/auth.py:L1-L22`

## Related Pages
- [Dependencies & Blast Radius](dependencies.md)
- [Oncall Runbook](runbook.md)
<!-- SERVICEATLAS:END generated -->
