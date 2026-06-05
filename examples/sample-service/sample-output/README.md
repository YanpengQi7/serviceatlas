# Sample Output

This directory shows the SRE knowledge ServiceAtlas generates from
[`examples/sample-service`](../). These docs are **illustrative of real-model
output** (e.g. `gpt-4.1-mini`) — hand-curated here so the example reads well
without requiring an API key in CI. Every citation points at a real line range
in the sample service.

- [`service-overview.md`](service-overview.md) — operator-facing overview
- [`dependencies.md`](dependencies.md) — runtime dependencies + blast radius
- [`runbook.md`](runbook.md) — oncall runbook
- [`observability.md`](observability.md) — observability coverage + gaps
- [`pr-impact.md`](pr-impact.md) — **flagship**: PR reliability impact report
- [`ask-example.md`](ask-example.md) — `serviceatlas ask` answer with citations

Run it yourself:

```bash
cd examples/sample-service
export OPENAI_API_KEY=sk-...
serviceatlas init && serviceatlas scan && serviceatlas generate
serviceatlas impact --since main
```

Or fully offline (deterministic placeholder prose, but **real** signal detection,
blast radius, and citations):

```bash
SERVICEATLAS_LLM=mock serviceatlas init && SERVICEATLAS_LLM=mock serviceatlas scan
SERVICEATLAS_LLM=mock serviceatlas impact --since main
```
