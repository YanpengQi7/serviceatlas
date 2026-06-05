# Observability Gaps

<!-- SERVICEATLAS:START generated -->
## What Exists

- **Metrics** — Prometheus counters and a read-latency histogram are defined and
  incremented on the read path `[S1]` `[S2]`.
- **Structured logging** — a configured logger is used on the DB read path `[S3]`.
- **Health checks** — `GET /health` plus Kubernetes liveness/readiness probes
  `[S4]` `[S5]`.

## Key Gaps (no evidence found)

- **No distributed tracing.** No spans around the external notification call or
  the DB/cache calls, so cross-service latency is invisible. Recommend wrapping
  `app/notify.py` and the cache/DB calls in spans.
- **No alert rules in the repo.** No PrometheusRule / alerting config found —
  notably **no alert on notification retry exhaustion or provider error rate**,
  despite that being a known failure mode (see [Known risks in the runbook](runbook.md)).
- **No dashboards** committed alongside the service.
- **No per-dependency error metrics.** Counters track request outcomes `[S2]`
  but there is no error-rate metric for Redis, the DB, or the notification API.

## Recommendations

1. Add a tracing span around the external notification call `[S6]`.
2. Add an alert on notification error rate / retry exhaustion.
3. Add error counters per dependency (Redis, DB, notify).

## Coverage & Gaps
### Coverage

| Category | Status | Evidence |
|----------|--------|----------|
| Health checks | ✅ Found (6) | `app/main.py:L23-L23`, `app/main.py:L25-L25`, `deploy/k8s.yaml:L35-L35`, `deploy/k8s.yaml:L37-L37` (+2 more) |
| Metrics | ✅ Found (6) | `app/main.py:L35-L35`, `app/main.py:L40-L40`, `app/main.py:L44-L44`, `app/telemetry.py:L10-L10` (+2 more) |
| Structured logging | ✅ Found (4) | `app/main.py:L43-L43`, `app/telemetry.py:L1-L1`, `app/telemetry.py:L12-L12`, `app/telemetry.py:L13-L13` |
| Tracing / spans | ⚠️ Not found | — |
| Alert rules | ⚠️ Not found | — |
| Dashboards | ⚠️ Not found | — |

## Source References
- `[S1] app/telemetry.py:L16-L20`
- `[S2] app/main.py:L33-L45`
- `[S3] app/telemetry.py:L12-L13`
- `[S4] app/main.py:L22-L25`
- `[S5] deploy/k8s.yaml:L35-L46`
- `[S6] app/notify.py:L16-L31`

## Related Pages
- [Service Overview](service-overview.md)
- [Dependencies & Blast Radius](dependencies.md)
- [Oncall Runbook](runbook.md)
<!-- SERVICEATLAS:END generated -->
