# Dependencies & Blast Radius

<!-- SERVICEATLAS:START generated -->
## Summary

The service depends on three infrastructure systems (PostgreSQL, Redis,
RabbitMQ) and one external HTTP API (the notification provider). `app/main.py` is
the hub; the worker is a second entry point.

## Runtime Dependencies

| Dependency | Used By | Failure Behaviour | Source |
|------------|---------|-------------------|--------|
| PostgreSQL | `app/db.py` | System of record; reads/writes fail if unavailable | `[S1]` |
| Redis | `app/cache.py` | **Cache reads raise → requests 5xx** (no try/except) | `[S2]` |
| RabbitMQ | `app/queue.py`, `app/worker.py` | Publishes lost (no retry); events not delivered | `[S3]` `[S4]` |
| Notification API | `app/notify.py` | Retried 3× with exponential backoff, then dropped | `[S5]` |

## Internal Dependencies (Blast Radius)

- `app/cache.py` → imported by `app/main.py`: a change here affects the read path.
- `app/db.py` → imported by `app/main.py`: affects both read and write paths.
- `app/notify.py` → imported by `app/worker.py`: affects the async fan-out path.
- `app/config.py` → imported by `app/main.py` and `app/worker.py`: affects both
  processes.

## Open Questions

- No timeouts are configured on the DB or Redis clients `[S1]` `[S2]`; only the
  notification client sets one `[S5]`. (A hung dependency could block threads.)

## Source References
- `[S1] app/db.py:L1-L11`
- `[S2] app/cache.py:L13-L20`
- `[S3] app/queue.py:L14-L25`
- `[S4] app/worker.py:L1-L35`
- `[S5] app/notify.py:L9-L31`

## Related Pages
- [Service Overview](service-overview.md)
- [Oncall Runbook](runbook.md)
<!-- SERVICEATLAS:END generated -->
