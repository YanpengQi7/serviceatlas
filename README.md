# ServiceAtlas

> **AI SRE knowledge compiler for production services.**

[![CI](https://github.com/YanpengQi7/serviceatlas/actions/workflows/ci.yml/badge.svg)](https://github.com/YanpengQi7/serviceatlas/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

ServiceAtlas analyses a service repository — code, configs, deployment manifests,
and CI/CD — and compiles it into **source-grounded SRE knowledge**: dependency &
blast-radius maps, oncall runbooks, and — the flagship — **PR reliability impact
reports** and an **observability gap analysis**. Every claim carries a validated
`file:line` citation, and the docs update from `git diff` as the code changes.

It is not "chat with your repo." It is an analysis tool aimed at the real work of
running software in production: oncall, incident response, dependency awareness,
and catching reliability risk *before* it ships.

---

## The Problem

- Reviewing a PR tells you if the code is *correct* — not whether it changes a
  retry budget, tightens a timeout, alters cache fallback, or touches a payment
  path. Reliability risk slips through.
- Runbooks rot. When Redis is down at 3am, the doc is stale or missing.
- New SREs re-derive the dependency graph and failure modes by hand, every time.

## The Solution

ServiceAtlas extracts **reliability signals** (retries, timeouts, circuit
breakers, env vars, feature flags, health checks, queue consumers, external HTTP
calls, auth/payment critical paths) with exact line locations, builds a
dependency graph, and turns them into:

1. **PR Reliability Impact** — `serviceatlas impact --since main` intersects the
   diff's changed lines with detected reliability signals, computes blast radius
   from the dependency graph, and writes a risk report + reviewer checklist +
   runbook-update suggestions. **Deterministic detection, LLM reasoning on top —
   all cited.**
2. **Oncall Runbook** — dependencies, health checks, failure modes, debugging
   checklist, observability gaps. Marks unknowns instead of inventing infra.
3. **Dependencies & Blast Radius** — what calls what, and what breaks if a given
   dependency goes down.
4. **Observability Gaps** — deterministic coverage of health checks / metrics /
   logging / tracing / alert rules / dashboards, with what's missing called out.

## Why It's Different

Generic "repo → wiki" tools summarise code. ServiceAtlas answers SRE questions:

- The **reliability signal extractor** finds the lines that actually matter for
  production, with `file:line` locations.
- **PR impact** is grounded: the "Changed Reliability-Sensitive Areas" table and
  blast radius are computed deterministically from signals + the dependency
  graph; the LLM only reasons over evidence it is handed.
- **Citations are validated** against real files and line ranges — invalid ones
  are stripped, never invented. That's the moat against plausible-sounding demos.

## Quickstart

```bash
git clone https://github.com/YanpengQi7/serviceatlas
cd serviceatlas
pip install -e ".[dev]"

export OPENAI_API_KEY=sk-...
export SERVICEATLAS_MODEL=gpt-4.1-mini   # optional (default)

serviceatlas init
serviceatlas scan /path/to/your/service
serviceatlas generate                    # -> docs/service-atlas/
serviceatlas impact --since main         # -> docs/service-atlas/pr-impact.md
```

No API key? The whole pipeline — including **real** signal detection, blast
radius, and citations — runs offline with deterministic placeholder prose:

```bash
SERVICEATLAS_LLM=mock serviceatlas generate
```

## CLI Usage

| Command | What it does |
|---------|--------------|
| `serviceatlas init [path]` | Create `.serviceatlas/` state + database |
| `serviceatlas scan [path]` | Scan code, config, and deploy files |
| `serviceatlas generate [--dry-run] [--only NAME]` | Generate the SRE doc set |
| `serviceatlas ask "question"` | Answer an oncall question (doc-first, source fallback) |
| `serviceatlas impact --since <ref>` | **PR reliability impact report** |
| `serviceatlas update --since <ref>` | Re-scan changed files, regenerate affected docs |

### Environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `OPENAI_API_KEY` | — | API key for live generation |
| `SERVICEATLAS_MODEL` | `gpt-4.1-mini` | Model name |
| `OPENAI_BASE_URL` | — | Custom OpenAI-compatible endpoint |
| `SERVICEATLAS_LLM` | — | Set to `mock` for deterministic offline output |
| `SERVICEATLAS_TEMPERATURE` | `0.1` | Sampling temperature |

## GitHub Action

Run ServiceAtlas on every pull request and have it post a reliability-impact
report as a sticky PR comment:

```yaml
# .github/workflows/pr-impact.yml
name: PR Reliability Impact
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  impact:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - id: sa
        uses: YanpengQi7/serviceatlas@main
        with:
          openai-api-key: ${{ secrets.OPENAI_API_KEY }}   # optional
      # ...then post steps.sa.outputs.report-path as a comment
```

The action computes the diff against the PR base branch, detects the changed
reliability-sensitive lines and blast radius **deterministically**, and (if
`OPENAI_API_KEY` is set) adds LLM risk reasoning on top. Without a key it runs in
mock mode — detection, blast radius, and citations are still real. See
[`action.yml`](action.yml) and [`.github/workflows/pr-impact.yml`](.github/workflows/pr-impact.yml).

> Note: PRs from forks receive a read-only token (and no secrets), so the comment
> step is skipped for them — a GitHub security default.

## Example Output

See [`examples/sample-service`](examples/sample-service) for a small realistic
service and [`examples/sample-service/sample-output`](examples/sample-service/sample-output)
for the SRE docs ServiceAtlas produces — including a
[PR reliability impact report](examples/sample-service/sample-output/pr-impact.md).

## How It Works

```
Repo Scanner  ->  Reliability Signal Extractor  ->  Dependency Graph Builder
      \                                                      /
       \--------------------  SQLite store  ----------------/
                                   |
        +--------------------------+--------------------------+
        |                          |                          |
  Doc Compiler            PR Impact Analyzer            Q&A (doc-first)
   (runbook, deps,      (diff ∩ signals + blast      (retrieval +
    overview)            radius + LLM reasoning)       citations)
                                   |
                          Citation Validator  ->  Markdown
```

1. **Scan** — walk the repo (code + YAML/JSON/TOML/Terraform/Dockerfile/k8s/CI),
   regex-extract symbols, routes, external systems, and **reliability signals**
   with line numbers; chunk into SQLite.
2. **Graph** — resolve imports into a module dependency graph; tag external
   systems (DB/cache/queue/HTTP).
3. **Analyse** — `impact` intersects diff hunks with signals, computes blast
   radius, and prompts the model with that evidence; **every citation is
   validated** before being written.

## Roadmap

- Deeper IaC parsing (Helm values, Terraform resources) and alert-rule detection
- `serviceatlas.toml` configuration
- Publish to PyPI + a tagged Marketplace action release

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md): `pip install -e ".[dev]"`, then
`ruff check .` and `pytest`.

## License

[MIT](LICENSE)
