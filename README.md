# ServiceAtlas

Lists the timeouts, retries, pool sizes, health checks and other reliability
settings that a pull request changes, with the old and the new value.

[![CI](https://github.com/YanpengQi7/serviceatlas/actions/workflows/ci.yml/badge.svg)](https://github.com/YanpengQi7/serviceatlas/actions/workflows/ci.yml)

These changes are easy to miss in review. They are one line long, and they often
sit in a pull request about something else. For example,
[grafana/mimir#17827](https://github.com/grafana/mimir/pull/17827) is called
"chore: update dskit for Memcached set batching change" and touches 120 files.
The report on it starts like this:

| | Setting | Before | After | Where |
|---|---|---|---|---|
| changed | Capacity: `chunks_cache.memcached.max_idle_connections` | `150` | `116` | `operations/helm/charts/mimir-distributed/values.yaml:161` |
| changed | Capacity: `index_cache.memcached.max_idle_connections` | `150` | `116` | `operations/helm/charts/mimir-distributed/values.yaml:170` |

It says nothing about most pull requests, because most do not change such a
setting: 1 report in 100 recent pull requests ([numbers below](#how-well-it-works)).

It reads the diff with patterns. No model, no account and no API key are needed,
and nothing leaves your machine.

## Use it as a GitHub Action

```yaml
# .github/workflows/reliability-settings.yml
name: Reliability settings
on: pull_request
permissions:
  contents: read
  pull-requests: write   # for the comment
concurrency:             # two quick pushes must not write two comments
  group: reliability-settings-${{ github.ref }}
  cancel-in-progress: true
jobs:
  settings:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: YanpengQi7/serviceatlas@main
```

It keeps one comment per `path` up to date, and writes none when there is nothing to
report. The report is also in the job summary. Pull requests from forks get a
read-only token from GitHub, so for them there is only the summary.

There is no release yet. To protect yourself from changes here, replace `main`
with a commit hash. The inputs are described in [action.yml](action.yml).

## Use it on your machine

With [uv](https://docs.astral.sh/uv/), in the repository you want to check:

```bash
uvx --from git+https://github.com/YanpengQi7/serviceatlas serviceatlas impact --since main
```

It compares your working tree with the commit where your branch left `main`.
New files count after `git add`. The tool writes only to `.serviceatlas/`, which
stays out of `git status`.

[Sample report](examples/sample-service/sample-output/pr-impact.md), made from
[this change](examples/make_change.py) to a small sample service.

## What it reports

| Kind | Examples of names |
|---|---|
| Timeout | `timeout`, `connectTimeoutMs`, `WithTimeout(...)`, `deadline` |
| Retry | `max_retries`, `backoff`, `maxAttempts` |
| Circuit breaker | `circuit_breaker` |
| Health check | `periodSeconds`, `failureThreshold`, `initialDelaySeconds`, `start_period` |
| Capacity | `pool_size`, `maxOpenConns`, `replicas`, `replicaCount`, `concurrency`, `maxConcurrentStreams`, `rate_limit` |
| Queue consumer | `prefetch_count`, `auto_ack`, `acks_late` |
| Environment variable | a variable the code starts or stops reading, or its default |

A setting is a name with a value: a number, a switch or a named constant.
`timeout=timeout` is not reported, and neither is a setting that only moved.
In YAML up to two keys above the name are shown, and a list item goes by its
`name:`, so you can see which probe of which container it is:
`web.livenessProbe.periodSeconds`.

It reads Python, JavaScript, TypeScript, Java, Go, YAML, JSON, TOML, Terraform
and Dockerfiles. Tests, docs, examples, lock files and CI config are left out.

Below the table it lists the files that import a file with a changed setting.
Only direct imports are followed.

It does not judge the change. Whether 116 connections are enough is for you to
decide.

## How well it works

I ran it on public pull requests from well-known projects:

| Pull requests | Result |
|---|---|
| 100 recent ones from 5 projects | 1 has a report. A wider text search of the other diffs found no missed setting. |
| 60 with a title about timeouts, retries, pool sizes or probes, from 31 projects | 28 change a setting. The report found 23 of them, and also reported 4 of the other 32. |

Not every row is worth your time: of 90 random rows from commits of 12 other projects,
68 named a real change of a setting. Most of the others were counters and function
names in code. In YAML, JSON, TOML and Dockerfiles 23 of 24 were right.

The rules were fixed before the runs in the table. The 28 were picked by an AI assistant
that read the diffs before it saw any report, so check them yourself:
[every pull request, the method and the misses](evidence/README.md).

It misses:

- values on another line than the name, such as a flag whose default is on its own
  line. A Go flag such as `Flag("retries", "...").` with `Default("3")` below it, a
  wrapped call such as `timeout=Timeout(` and the `name:` and `value:` lines
  of a Kubernetes variable are read together.
- settings passed as text, such as `setProperty("mail.smtp.timeout", "10000")`
- `setTimeout(...)`, because in browser code it is nearly always a timer
- `retry: false` that is new or gone in JavaScript and TypeScript, because it is
  nearly always an option of a query hook. A change from or to a number is reported.
- file types it does not read, such as `.vue`, `.sh`, `.env` and Jsonnet

## Other commands

`serviceatlas generate` writes two pages to `docs/service-atlas/`: the external
systems named in the code with the most imported files, and
[which kinds of observability code it found](examples/sample-service/sample-output/observability.md).
"Not found" there means that no line matched. Text you add outside the markers
in these pages is kept.

`serviceatlas ask "question"` lists the places in the code that match the words
of a question.

### With a model (optional, not evaluated)

If you set `OPENAI_API_KEY`, a model adds a review to the report, `generate` also
writes a service overview and a runbook, and `ask` writes an answer. The code for
this is tested only against a local stand-in for the API. I have not measured how
good the text is.

- **Excerpts of your code are sent to the API.** They are not checked for secrets.
- Line references that do not exist are removed. Nothing checks that an existing
  line supports the sentence next to it.

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | none | Turns the model on. Install with the `llm` extra. |
| `OPENAI_BASE_URL` | OpenAI | Another API with the same format |
| `SERVICEATLAS_MODEL` | `gpt-4.1-mini` | Model name |
| `SERVICEATLAS_TEMPERATURE` | `0.1` | Sampling temperature |
| `SERVICEATLAS_LLM` | none | `off` ignores the key |

## Related

[flake8-tmo](https://github.com/YanpengQi7/flake8-tmo) finds Python clients that
have no timeout at all. ServiceAtlas shows changes to values that exist, in more
languages.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). A pull request where the report is wrong
or silent is the most useful thing you can send. License: [MIT](LICENSE).
