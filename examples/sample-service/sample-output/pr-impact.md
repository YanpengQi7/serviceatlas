# PR Reliability Impact Report

> Example produced by `serviceatlas impact --since main` after a PR that bumps the
> notification client's retry count from 3 to 6 and lowers its timeout.

<!-- SERVICEATLAS:START generated -->
## Summary

This PR changes retry and timeout behaviour on the external notification path in
`app/notify.py`. These are reliability-sensitive knobs on a fan-out dependency
`[S1]` `[S2]`.

## Potential Risks

- **Retry amplification.** Increasing `MAX_RETRIES` while retries remain
  unjittered means many workers can retry in lockstep during a provider outage,
  amplifying downstream load `[S1]`.
- **Tighter timeout.** Lowering `NOTIFY_TIMEOUT` raises the chance of spurious
  timeouts under normal latency variance, which (combined with more retries)
  compounds load `[S2]`.
- **No circuit breaker.** There is no breaker around the notification call, so
  failures are not shed; uncertain whether downstream can absorb the extra
  retries.

## Suggested Reviewer Checklist

- [ ] Confirm the new retry budget (attempts × timeout) is acceptable worst-case.
- [ ] Add jitter to the backoff before increasing retry count `[S1]`.
- [ ] Consider a circuit breaker / failure budget for the notification provider.
- [ ] Verify there is an alert on notification error rate (none found in repo).

## Runbook Updates Needed

- Update **Common Failure Modes → Notification provider outage** to reflect the
  new retry count and timeout `[S1]` `[S2]`.

## Changed Reliability-Sensitive Areas
| Area | Changed line | Location |
|------|-------------|----------|
| Retry / backoff | `MAX_RETRIES = int(os.environ.get("NOTIFY_MAX_RETRIES", "6"))` | `app/notify.py:L11-L11` |
| Timeout / deadline | `resp = requests.post(NOTIFY_URL, json=message, timeout=REQUEST_TIMEOUT)` | `app/notify.py:L24-L24` |

## Blast Radius
- `app/notify.py` is imported by: `app/worker.py`

## Changed Files
- `app/notify.py`

## Sources
- `[S1] app/notify.py:L11-L11`
- `[S2] app/notify.py:L24-L24`
<!-- SERVICEATLAS:END generated -->
