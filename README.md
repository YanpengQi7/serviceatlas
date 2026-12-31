# ServiceAtlas

Lists the timeouts, retries, pool sizes, health checks and other reliability
settings that a pull request changes in configuration files, with the old and the new
value.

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
setting: 239 of 10,324 commits in 28 projects get a report ([numbers below](#how-well-it-works)).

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
      # The commit to run. The newest one: git ls-remote https://github.com/YanpengQi7/serviceatlas main
      - uses: YanpengQi7/serviceatlas@a53c4ccd747c1239e3e5ddb99a655017a538217a
```

It keeps one comment per `path` up to date, and writes none when no configuration file
changes a setting. If a later push takes the change back, the comment says so. The report is
also in the job summary, and so is the number of changed settings in other files. Pull
requests from forks get a read-only token from GitHub, so for them there is only the summary.

There is no release yet, so the example names a commit. With `@main` a later change here would
run in your workflow, which can write to pull requests. The inputs are described in [action.yml](action.yml). The output
`changed` is `true` if the report lists a setting, so by default a change in code alone
gives `false`.

Changed on `main` after 0.2.0: only configuration files are reported by default. Before,
program code was too. `include-code: true` brings that back.

## Use it on your machine

With [uv](https://docs.astral.sh/uv/), in the repository you want to check:

```bash
uvx --from git+https://github.com/YanpengQi7/serviceatlas serviceatlas impact --since main
```

It compares your working tree with the commit where your branch left `main`.
New files count after `git add`. The tool writes only to `.serviceatlas/`, which
stays out of `git status`. The exit code is 0 with and without changed settings, and 1 if
the comparison failed. `.serviceatlas/pr-impact.md` exists only if a setting is listed.

[Sample report](examples/sample-service/sample-output/pr-impact.md), made from
[this change](examples/make_change.py) to a small sample service.

## What it reports

| Kind | Examples of names |
|---|---|
| Timeout | `timeout`, `connectTimeoutMs`, `proxy_read_timeout`, `deadline` |
| Retry | `max_retries`, `backoff`, `maxAttempts` |
| Circuit breaker | `circuit_breaker` |
| Health check | `periodSeconds`, `failureThreshold`, `initialDelaySeconds`, `start_period` |
| Capacity | `pool_size`, `maxOpenConns`, `replicas`, `replicaCount`, `workers`, `threads`, `concurrency`, `maxUnavailable`, `terminationGracePeriodSeconds`, `rate_limit` |
| Queue consumer | `prefetch_count`, `auto_ack`, `acks_late` |
| Environment variable | only with `--include-code`: a variable the code starts or stops reading, or its default |

A setting is a name with a value: a number, a switch or a named constant.
`timeout: {{ .Values.timeout }}` alone is not reported, and neither is a setting that
only moved. In YAML up to two keys above the name are shown, and a list item goes by its
`name:`, so you can see which probe of which container it is:
`web.livenessProbe.periodSeconds`. A command line flag inside such a file counts too,
for example `--timeout=30` in the `args` of a container or the `CMD` of a Dockerfile.

It does not judge the change. Whether 116 connections are enough is for you to
decide.

### Credentials

`.env` and similar files hold passwords next to timeouts. A setting whose name ends in a word
such as `TOKEN`, `PASSWORD` or `API_KEY` is not reported. A value in a configuration file is
shown only if it consists of numbers, durations, switches, words, constants and references to
them; otherwise the report says *not shown*, and the value is only in the diff. In program code
(`--include-code`) values that look like a credential are held back, which is less strict. A
credential that is a plain word or number, under a name that does not say so, cannot be
recognized.

### Which files

Only configuration files, by name and type:

| Files | Notes |
|---|---|
| `.yaml`, `.yml` | Kubernetes, Helm values and templates, Compose, `application.yml` |
| `_*.tpl` | Helm helpers |
| `Dockerfile*`, `*.Dockerfile`, `Containerfile*` | without `RUN`, which builds the image |
| `.toml`, `.tf`, `.tfvars`, `.hcl` | |
| `.properties`, `.ini`, `.env`, `.env.*`, `*.env` | also `.env.example` |
| `.service`, `.timer`, `.socket` | systemd |
| `.conf`, `.cfg`, `.cnf`, `Caddyfile`, `Procfile` | nginx, HAProxy, PostgreSQL, Redis: lines with one name and one value |
| `.json`, `.jsonc`, `.json5` | only if the file name contains `config`, `settings`, `options`, `values`, `param`, `deploy`, `taskdef` or `daemon`, or a directory is called `config`, `deploy`, `k8s`, `helm`, `infra` or the like. Most other JSON is data. |

The same with `.tpl`, `.tmpl`, `.gotmpl`, `.template` or `.j2` at the end, such as
`nginx.conf.template`.

Not configuration files, even if they look like one: program code, including `settings.py` and
`next.config.js`; package manifests (`package.json`, `pyproject.toml`, `Cargo.toml`);
settings of developer tools (`tsconfig.json`, `.golangci.yml`, `.*rc`); OpenAPI files and
JSON schemas; Grafana dashboards.

If settings changed there, the report says how many. **To list them, use
`--include-code`** (in the Action: `include-code: true`). Python, JavaScript, TypeScript,
Java and Go are read then, and environment variables that the code starts or stops
reading count too. Below the table are the files that directly import a file with a
changed setting. Expect more noise: about one row in three from code is a counter, a
function name or the like.

Never read: tests, docs, examples and samples, lock files, generated and vendored
code, CI (`.github/`, `ci/`, `.gitlab-ci.yml`, `cloudbuild.yaml`, `Dockerfile.ci`), and Compose
files for tests. XML, shell scripts and Jsonnet are not read either.

## How well it works

Measured twice, each time on up to 380 recent commits of projects that had not been looked at
before. The second check was made by an AI assistant that had not written the rules:

| Question | First check, 17 projects | Second check, 28 other projects |
|---|---|---|
| How often does it report? | 88 of 6,460 commits (1.4%). With `--include-code` 221 (3.4%). | 239 of 10,324 commits (2.3%). With `--include-code` 353 (3.4%). |
| Are the rows right? | 97 of 110 random rows (88%). 8 of the 13 others are values that one project tests its charts with. | 91 of 100 random rows |
| What does it miss? | 132 commits change a line in a configuration file that has a number and a word such as timeout, retry, pool, probe or replica. 83 got a report. Of the other 49, one changes a setting: the replicas of a search index. | Of 200 such commits, 76 got a report. Of the other 124, two change a setting. |

After each check a few names were added and a few kinds of files left out because of what
it found. The rows and the misses were judged before that, and the number of reports was counted
after it, so that number is not from untouched projects. Nearly all rows were in
YAML files, most of them of Helm charts. Files such as `.properties`, `.ini`, `.env` and systemd
units are tested with written examples, but hardly occurred in the second check.

If the change is in code, the default says only that something was left out. In 28
pull requests about timeouts, retries, pools or probes, nearly all changed code: 2 get
a report by default, 25 with `--include-code`.

AI assistants judged the rows and commits by reading the diffs, and no person has checked it:
[the method, the edge cases and older numbers](evidence/README.md).

It misses:

- values on another line than the name, such as a flag whose default is on its own
  line. The `name:` and `value:` lines of a Kubernetes variable are read together, and so
  are a wrapped call such as `timeout=Timeout(` and a Go flag with `.Default("3")` below it.
- a value that has no name, or an unusual one, such as `timeout 5 curl ...` in a script or
  `restart: on-failure:5`
- settings passed as text, such as `setProperty("mail.smtp.timeout", "10000")`
- in code, `setTimeout(...)`, because in browser code it is nearly always a timer
- `retry: false` that is new or gone in JavaScript and TypeScript, because it is
  nearly always an option of a query hook. A change from or to a number is reported.
- file types it does not read, such as `.xml`, `.sh`, `.vue` and Jsonnet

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

- **Excerpts of your code are sent to the API.** They are not checked for secrets, and the
  review, which is part of the comment, could repeat one.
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
