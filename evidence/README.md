# How the report was checked

[results.md](results.md) lists what the tool says about 260 public pull requests.
[run.py](run.py) downloads the diffs and writes that file again:

```bash
pip install -e .
python evidence/run.py
```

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
