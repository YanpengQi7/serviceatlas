# Reliability settings changed

| | Setting | Before | After | Where |
|---|---|---|---|---|
| removed | Timeout: `api.livenessProbe.timeoutSeconds` | `2` | — | `deploy/k8s.yaml:41` (old file) |
| changed | Capacity: `database.pool_size` | `5` | `50` | `config/settings.yaml:14` |

Not shown: 2 changed settings outside configuration files, such as in program code. To see them, use `--include-code`, or `include-code: true` in the GitHub Action.

<sub>Changed files: 3. Tests, docs, examples, lock files and CI config are left out. A value on another line than its name can be missed.</sub>
