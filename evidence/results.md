# Results

Written by `python evidence/run.py`. See [README.md](README.md).

## Pull requests with a title about timeouts, retries, pool sizes or probes

27 of 60 have a report, 81 rows in total.

28 of them are labelled as changing a setting. The report found 23 of those, and 4 others.

| Pull request | Changes a setting (label) | Reported |
|---|---|---|
| [cert-manager/cert-manager#5232](https://github.com/cert-manager/cert-manager/pull/5232) | yes | `timeout`, `Timeout`, `WithTimeout`, `defaultACMEHTTPTimeout`, `DefaultControllerContextTimeout` |
| [dexidp/dex#5305](https://github.com/dexidp/dex/pull/5305) | yes | `Timeout`, `defaultTimeout` |
| [apache/pinot#15010](https://github.com/apache/pinot/pull/15010) | yes | `_socketTimeoutMs`, `DEFAULT_CONNECTION_REQUEST_TIMEOUT_MS`, `connectionTimeout`, `_connectionTimeoutMs` |
| [grafana/grafana#138619](https://github.com/grafana/grafana/pull/138619) | yes | `MigrationStatementTimeout` |
| [novuhq/novu#4073](https://github.com/novuhq/novu/pull/4073) | yes | `NODE_ENV`, `minPoolSize`, `MONGO_MIN_POOL_SIZE` |
| [getredash/redash#5783](https://github.com/getredash/redash/pull/5783) | yes | `REDASH_GUNICORN_TIMEOUT` |
| [temporalio/temporal#7457](https://github.com/temporalio/temporal/pull/7457) | yes | nothing |
| [novuhq/novu#9891](https://github.com/novuhq/novu/pull/9891) | yes | `connectionTimeout`, `socketTimeout` |
| [grafana/mimir#10407](https://github.com/grafana/mimir/pull/10407) | yes | nothing |
| [cert-manager/cert-manager#7796](https://github.com/cert-manager/cert-manager/pull/7796) | yes | `authorizationTimeout` |
| [temporalio/temporal#12893](https://github.com/temporalio/temporal/pull/12893) | no | `retryState`, `retryIntervalSource`, `TimeoutType`, `IsRetryableTimeout`, `timeoutType`, `retriesRemaining`, `CalculateExponentialRetryInterval`, `PendingRetryType`, `retryOutlivesScheduleToClose`, `advanceRetry`, `handoffDeadlines`, `validateAndNormalizeTimeouts` |
| [cert-manager/cert-manager#7798](https://github.com/cert-manager/cert-manager/pull/7798) | yes | `authorizationTimeout` |
| [getredash/redash#7867](https://github.com/getredash/redash/pull/7867) | yes | `timeout` |
| [ToolJet/ToolJet#11907](https://github.com/ToolJet/ToolJet/pull/11907) | yes | `timeoutMs` |
| [prometheus/prometheus#5649](https://github.com/prometheus/prometheus/pull/5649) | yes | `MaxRetries` |
| [supabase/supabase#48103](https://github.com/supabase/supabase/pull/48103) | no | `timeoutMs`, `DEFAULT_TIMEOUT` |
| [keycloak/keycloak#43594](https://github.com/keycloak/keycloak/pull/43594) | yes | nothing |
| [open-telemetry/opentelemetry-collector-contrib#47655](https://github.com/open-telemetry/opentelemetry-collector-contrib/pull/47655) | yes | `TimeoutSettings` |
| [PrefectHQ/prefect#22238](https://github.com/PrefectHQ/prefect/pull/22238) | yes | `retry` |
| [appsmithorg/appsmith#41591](https://github.com/appsmithorg/appsmith/pull/41591) | yes | `timeout`, `CONSOLIDATED_API_TIMEOUT_MS` |
| [apache/druid#20955](https://github.com/apache/druid/pull/20955) | no | `DEFAULT_UNUSED_CONNECTION_TIMEOUT_DURATION`, `DEFAULT_CONNECT_TIMEOUT_DURATION`, `readTimeout`, `unusedConnectionTimeout`, `clientConnectTimeout`, `connectTimeout`, `defaultQueryTimeout`, `maxQueryTimeout` |
| [open-telemetry/opentelemetry-collector-contrib#7587](https://github.com/open-telemetry/opentelemetry-collector-contrib/pull/7587) | yes | `defaultTimeoutInterval` |
| [feast-dev/feast#7003](https://github.com/feast-dev/feast/pull/7003) | yes | `TimeoutSeconds` |
| [mlflow/mlflow#27943](https://github.com/mlflow/mlflow/pull/27943) | no | `timeout_seconds`, `timeout_ms` |
| [Infisical/infisical#6026](https://github.com/Infisical/infisical/pull/6026) | yes | `CONNECTION_TIMEOUT` |
| [grafana/mimir#8496](https://github.com/grafana/mimir/pull/8496) | yes | nothing |
| [Infisical/infisical#2340](https://github.com/Infisical/infisical/pull/2340) | yes | nothing |
| [mlflow/mlflow#22682](https://github.com/mlflow/mlflow/pull/22682) | yes | `max_retries` |
| [supabase/supabase#51385](https://github.com/supabase/supabase/pull/51385) | yes | `timeout`, `timeoutMs`, `PG_NET_DEFAULT_TIMEOUT_MS` |
| [hashicorp/consul#23267](https://github.com/hashicorp/consul/pull/23267) | yes | `HTTPReadTimeout`, `HTTPWriteTimeout` |
| [RocketChat/Rocket.Chat#18549](https://github.com/RocketChat/Rocket.Chat/pull/18549) | yes | `HTTP_DEFAULT_TIMEOUT`, `envTimeout`, `timeout` |
| [appsmithorg/appsmith#36631](https://github.com/appsmithorg/appsmith/pull/36631) | yes | `MAX_CONNECTION_POOL_SIZE` |

## Recent pull requests, not used while writing the rules

1 of 100 have a report, 12 rows in total.

| Pull request | Changes a setting (label) | Reported |
|---|---|---|
| [grafana/mimir#17827](https://github.com/grafana/mimir/pull/17827) |  | `max_idle_connections`, `max-async-concurrency` |

## Recent pull requests, used while writing the rules

3 of 100 have a report, 4 rows in total.

| Pull request | Changes a setting (label) | Reported |
|---|---|---|
| [getredash/redash#7867](https://github.com/getredash/redash/pull/7867) |  | `timeout` |
| [getredash/redash#7854](https://github.com/getredash/redash/pull/7854) |  | `NODE_ENV` |
| [GoogleCloudPlatform/microservices-demo#3630](https://github.com/GoogleCloudPlatform/microservices-demo/pull/3630) |  | `concurrency` |
