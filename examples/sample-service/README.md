# Sample Service

A tiny but realistic "notes" API used to demonstrate ServiceAtlas.

It is deliberately small yet includes the moving parts a real service has — and
the reliability signals an SRE tool should detect:

- REST API routes (FastAPI-style) + an auth-gated write path
- Auth middleware (bearer token) — a critical path
- A database access layer (PostgreSQL via a thin repository)
- A Redis cache layer
- A queue producer + a background worker (queue consumer)
- An external HTTP notification client with **retries + timeout + backoff**
- Config loaded from environment variables (incl. a required secret)
- A Dockerfile and a Kubernetes Deployment with liveness/readiness probes
- A few **intentional failure modes** so the runbook and PR-impact reports have
  real material (see [`sample-output/runbook.md`](sample-output/runbook.md))

This is illustrative code, not a runnable production service.

See [`sample-output/`](sample-output) for the SRE docs ServiceAtlas generates from it.
