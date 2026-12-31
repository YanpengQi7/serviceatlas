# Reliability settings changed

| | Setting | Before | After | Where |
|---|---|---|---|---|
| removed | Timeout: `api.livenessProbe.timeoutSeconds` | `2` | — | `deploy/k8s.yaml:41` (old file) |
| changed | Environment variable: `NOTIFY_TIMEOUT` | `"2.0"` | `"0.5"` | `app/notify.py:10` |
| changed | Environment variable: `NOTIFY_MAX_RETRIES` | `"3"` | `"8"` | `app/notify.py:11` |
| changed | Capacity: `database.pool_size` | `5` | `50` | `config/settings.yaml:14` |

## Files that import the changed files

- `app/notify.py`: `app/worker.py`

<sub>Changed files: 3. Tests, docs, examples, lock files and CI config are left out. A value on another line than its name can be missed.</sub>
