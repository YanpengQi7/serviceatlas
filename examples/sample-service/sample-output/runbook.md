# Oncall Runbook

<!-- SERVICEATLAS:START generated -->
## Service Purpose

FastAPI notes service backed by PostgreSQL, with a Redis read-through cache and a
RabbitMQ → external-notification fan-out `[S1]` `[S4]`.

## Critical User Flows

- Read note (`GET /notes/{id}`), create note (`POST /notes`, auth-gated) `[S1]`.
- Async notification fan-out via the worker `[S4]`.

## External Dependencies

| Dependency | Failure impact |
|------------|----------------|
| PostgreSQL `[S5]` | Reads/writes fail; system of record down |
| Redis `[S2]` | Cache reads raise → `GET /notes/{id}` returns 5xx |
| RabbitMQ `[S3]` `[S4]` | Events not produced/consumed |
| Notification API `[S6]` | Notifications retried then dropped; possible retry amplification |

## Health Checks

- `GET /health` returns `{"status": "ok", "db": <bool>}` from a live `SELECT 1` `[S1]`.
- Kubernetes liveness/readiness probes hit `/health` `[S7]`.

## Startup / Shutdown

- Startup builds DB/cache/queue clients at import; a missing `AUTH_TOKEN` aborts
  startup (fail-fast) `[S8]`.
- No explicit shutdown hooks (Unknown).

## Common Failure Modes

- **Redis down** → `Cache.get` raises, note reads 5xx. Mitigation: wrap in
  try/except and fall through to the DB `[S2]`.
- **Broker down** → publishes fail with no retry; events lost `[S3]`.
- **Worker crash mid-event** → message acked before processing → event lost `[S4]`.
- **Notification provider outage** → unjittered retries across workers may
  amplify load `[S6]`.

## Debugging Checklist

1. `GET /health` — is `db` true?
2. Check Redis (`REDIS_URL`); if down, expect note-read 5xx `[S2]`.
3. Check RabbitMQ; inspect `note_events` depth.
4. Check the notification provider error rate; watch for retry storms `[S6]`.
5. Verify `AUTH_TOKEN`, `DATABASE_URL`, `REDIS_URL`, `QUEUE_URL` are set `[S8]`.

## Observability

- Health endpoint exists `[S1]`. No metrics, structured logs, traces, or alert
  rules were found in the sources (Unknown — likely a gap).

## Unknowns

- Timeout/circuit-breaker settings for DB and Redis; dashboards; alert rules.

## Source References
- `[S1] app/main.py:L1-L48`
- `[S2] app/cache.py:L13-L20`
- `[S3] app/queue.py:L14-L25`
- `[S4] app/worker.py:L1-L35`
- `[S5] app/db.py:L1-L32`
- `[S6] app/notify.py:L9-L31`
- `[S7] deploy/k8s.yaml:L35-L46`
- `[S8] app/config.py:L18-L25`

## Related Pages
- [Service Overview](service-overview.md)
- [Dependencies & Blast Radius](dependencies.md)
<!-- SERVICEATLAS:END generated -->
