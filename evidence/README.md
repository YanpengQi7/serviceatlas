# How the report was checked

[results.md](results.md) lists what the tool says about 260 public pull requests.
[run.py](run.py) downloads the diffs and writes that file again:

```bash
pip install -e .
python evidence/run.py
```

## Configuration files only

By default only settings in configuration files are reported now. Everything from "The three
sets" on was measured before, on all files, so it describes `--include-code`.

**Commits.** The last 380 commits without merges of each of 17 projects that had not been
used before: the Helm charts of CloudNativePG, Datadog, Jenkins, Ory, Splunk OpenTelemetry
Collector and Traefik; apollo, conductor-community, hertzbeat, ingress-nginx, jumpserver,
mailcow, minio/operator, netbox-docker, opentelemetry-demo, penpot and zabbix-docker. The
rules were fixed on other projects first. After the check a few names were added
(`stop_grace_period`, `proxy_next_upstream_tries`) and files such as `collector.test.yaml` left
out. The number of reports is from after that, the two samples are from before.

**Rows.** At most 4 random rows per commit, then 110 of these at random. 97 are right: a
reliability setting of the service changed as the row says. The 13 others: 8 from
`hacks/values/` in ory/k8s, where the charts are tested, 2 from a log filter called
`retryattempts`, 1 from a schema, 1 from a test configuration and 1 limit of a test runner.

**Misses.** All 132 commits with a changed line in a configuration file that has a number or a
switch and a word such as timeout, retry, pool, workers, replica, probe, threshold or grace
period. 83 have a report, 6 of these only with rows like the wrong ones above. In the 49
others one setting changed (`indexReplicasCount=0`). A change without any of these words would
have gone unnoticed, and a commit with a report can still miss a single line.

**A second check**, by an AI assistant that had not written the rules, on up to 380 commits
without merges of each of 28 other projects: argo-helm, the Helm charts of authentik, Nextcloud,
Mastodon, Harbor, Vault, KEDA, Jaeger, OpenTelemetry, JupyterHub, Kong, APISIX, SkyWalking and
SigNoz; docker-zulip, nextcloud/all-in-one, seata, spring-petclinic-microservices, dify, longhorn,
hydra, gitpod, pgbouncer, thingsboard, discourse_docker, shenyu, zipkin and rook.

- Rows: at most 4 per commit, then 100 at random. 91 are right. The 9 others: 2 from
  `.cirrus.yml`, 2 from values for chart tests, 1 each from an end-to-end test, a benchmark, a
  performance test and a shell script inside a YAML file, and 1 right setting shown as `1s"`.
- Misses: 654 commits change a line in a configuration file, tests and CI included, with a
  number or switch and one of the words above or `interval`. Of 200 at random, 76 have a report.
  Of the 124 others, 2 change a setting: `workerConnections` and a bare `attempts`.
- Changed because of it: `.cirrus.yml` and directories such as `shop-e2e/` are left out,
  `workerConnections`, `minThreads` and `maxThreads` count, and a value inside a string ends
  before the next parameter. The number of reports in the README is from after that.

**Edge cases**, decided on the commits of the other projects:

| File | Decision | Why |
|---|---|---|
| JSON | only if the name or directory says configuration | Without this, recorded HTTP responses gave rows such as `X-RateLimit-Remaining`. |
| `package.json`, `Cargo.toml`, `pyproject.toml` | not configuration | They describe the build. Rows were versions of packages and settings of test runners. |
| `.golangci.yml`, `tsconfig.json`, `.*rc` | not configuration | They set up tools of the developers. |
| `settings.py`, `next.config.js` | code | They are programs, and the same noise as in other code comes with them. |
| `application.yml`, `application.properties` | configuration | |
| `RUN` in a Dockerfile | not read | `curl --retry 5` there builds the image. `ENV`, `CMD`, `ENTRYPOINT` and `HEALTHCHECK` count. |
| `values-test.yaml` | configuration | It may belong to an environment called test. |
| `docker-compose.integration.yml` | never read | |
| rendered manifests and release bundles in the repository | configuration | They are installed. The same change can be listed twice. |

**The older sets.** Of the 28 pull requests labelled as changing a setting, the default
reports 2 and `--include-code` 25. Of the 200 recent ones, the default reports 1. This is from
the diffs built with `git`, described below.

## The three sets

[pull_requests.json](pull_requests.json) holds them.

- **`recent-1`**: 100 recent pull requests from Redash, listmonk, Mealie and
  Google's microservices-demo. Used while writing the rules, so the result says
  little about other projects.
- **`recent-2`**: 100 recent pull requests from paperless-ngx, oauth2-proxy,
  Mimir, Infisical and Temporal. Not looked at before the rules were fixed.
- **`about-settings`**: 60 merged pull requests from 31 projects, found by
  searching titles for "increase timeout", "add timeout", "default timeout",
  "increase retries", "max retries", "connection pool size" and "readiness
  probe" in 38 projects. At most four per project, then 60 of those at random.
  Not looked at before the rules were fixed.

Pull requests by bots were left out everywhere. Dependency updates were left out
of the recent sets, and tests, docs and reverts out of `about-settings`.

## The labels

For `about-settings`, `changes_a_setting` says whether the diff changes a
concrete reliability value outside tests, docs, examples and CI config. An AI
assistant (Claude) set the labels from the diffs, and saved them before running
the tool on this set. They were not changed afterwards. No second reader checked
them, and a few are open to debate.

For `recent-2`, the assistant searched the changed lines for a wider list of
words and read the hits. It found no setting change that the report missed. A
change without any of these words would have gone unnoticed.

After the runs, one rule changed: a new default of an environment variable is
now one row instead of two. It did not change which pull requests get a report.

Later more rules changed, because of commits in other projects, such as Sentry's
self-hosted setup, the Prometheus Helm charts and Open WebUI: wrapped calls are
read as one value, a command line flag ends at the next space, and variables that
only moved inside a file are left out. `results.md` is older than these changes.
To check them, the diffs were built again with `git` for all but one pull request.
That needs a guess of the base commit, so about ten of these diffs are not the ones
GitHub shows. On the same diffs, old and new rules report the same pull requests,
with a few more rows in four of them.

The keys above a YAML name (`web.livenessProbe.periodSeconds`) are read from the
whole file. `run.py` has only the diffs, so `results.md` shows the bare name.

## The five misses in `about-settings`

| Pull request | Why |
|---|---|
| temporal#7457 | The default of a flag stands alone on its line. |
| mimir#10407 | The new limit is `time.Minute`, which has no number in it. |
| keycloak#43594 | `setProperty("mail.smtp.timeout", "10000")`: the name is text. |
| mimir#8496 | A command line flag with its default in the middle of a call. Reported since the check below. |
| infisical#2340 | `res.raw.setTimeout(...)` looks like a browser timer. |

## The four extra reports

druid#20955 writes the same durations in another way. supabase#48103 moves a
default into a constant. mlflow#27943 computes a timeout from a new setting that
is empty by default. temporal#12893 is noise: constants named `TIMEOUT_TYPE_...`
look like values.

## Row by row, on other projects

A later check, by an AI assistant that had not written the rules, drew random rows
from commits of projects that were not used before, and compared each one with its
diff. A row counts as right if a reliability setting of the service, or a variable
that it reads, changed as the row says. Counters, computed values, test helpers and
build config count as wrong.

| Commits | Rows checked | Right |
|---|---|---|
| 380 each from 14 projects, before the fixes that came out of this check | 110 | 72 (65%) |
| 380 each from 12 other projects, after nearly all of them | 90 | 68 (76%) |

The wrong rows that are left are mostly local variables and function names such as
`retryDelay = 0`, `retryTimes := len(leaders) + 1` and `createWithRetry(ctx, id)`.

Of 130 commits of the 12 projects with a changed line that has both a number and a
word such as timeout, retry, pool or replicas, 77 change a setting. 74 of them get a report,
against 67 before. The misses were a timeout without a name (`get(30, SECONDS)`), a
bare `workers := max(...)` and a limit on a delay in a validator.

## Before version 0.2.0

The first version matched words such as `order`, `token` and `try:` on changed
lines. On `recent-1` it reported 742 lines in 41 of 100 pull requests, mostly in
tests. It could not show an old value, said nothing when a timeout was removed,
and ignored everything after the sixth match in a file. This count comes from
running commit `5f39340` on the merge commits of the same pull requests.
