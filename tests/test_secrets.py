"""A credential must never reach the report, which goes to a comment and the job summary."""

import pytest

from serviceatlas.scan.secrets import names_credential, plain_value
from serviceatlas.update.gitdiff import DiffResult, Hunk
from serviceatlas.update.impact import ReliabilityImpactReport
from serviceatlas.update.settings import changed_settings


def _report(path, new, old="", root=None):
    if root:
        (root / path).write_text(new)
    lines = [list(enumerate(t.split("\n"), 1)) if t else [] for t in (old, new)]
    changes = changed_settings(DiffResult([path], "", {path: [Hunk(*lines)]}, root))
    return ReliabilityImpactReport([path], changes).render()


@pytest.mark.parametrize(("path", "text"), [
    (".env", "DB_TIMEOUT_TOKEN=S3cret"),
    (".env", "HEALTHCHECK_PASSWORD='S3cret'"),
    (".env", "RETRY_PASSWORD_PROD=S3cret"),
    (".env", "HEALTHCHECK_URL=https://hc-ping.com/S3cret"),
    (".env", "RETRY_QUEUE_URL=redis://:S3cret@cache:6379/0"),
    (".env", "DATABASE_URL=postgres://db/app?connect_timeout=10&password=S3cret"),
    (".env", 'RETRY_TEXT="1\nretry: S3cret"'),
    ("a.properties", "spring.retry.password=S3cret"),
    ("pgbouncer.ini", "retry_db = host=db password=S3cret"),
    ("app.service", "Environment=RETRY_TOKEN=S3cret"),
    ("nginx.conf", 'proxy_read_timeout 60s; proxy_set_header Authorization "Basic S3cret";'),
    ("app.conf", "pool_size=5 password=S3cret"),
    ("a.yaml", 'dsn: "host=db connect_timeout=10 password=S3cret"'),
    ("a.yaml", "url: jdbc:mysql://db/app?connectTimeout=10&password=S3cret"),
    ("a.yaml", "retry: {attempts: 3, password: S3cret}"),
    ("a.yaml", "- name: RETRY_API_KEY\n  value: S3cret"),
    ("a.yaml", "healthcheck: mysqladmin ping -uroot -pS3cret"),
    ("a.yaml", "timeout: ${POOL_TIMEOUT:-S3cret}"),
    ("a.yaml", 'timeout: {{ .Values.x | default "S3cret" }}'),
    ("main.tf", 'retry = { attempts = 3, token = "S3cret" }'),
    ("Dockerfile", "ENV RETRY_TOKEN=S3cret"),
    ("a.py", 'x = os.getenv("DB_PASSWORD", "S3cret")'),
    ("a.py", 'x = os.getenv("REDIS_URL", "redis://:S3cret@cache/0")'),
    ("a.py", 'x = with_retry(Client, password="S3cret", n=5)'),
])
def test_credential_is_never_shown(path, text):
    for report in (_report(path, text), _report(path, "", text), _report(path, text, text.replace("S3cret", "5"))):
        assert "S3cret" not in report


@pytest.mark.parametrize("key", ["sk-live12345678", "https://user:S3cret@db"])
def test_key_above_a_setting_can_be_a_credential(key, tmp_path):
    report = _report("limits.yaml", f'limits:\n  "{key}":\n    timeout: 5', root=tmp_path)
    assert "`limits.….timeout`" in report and key not in report


def test_number_next_to_a_credential_is_still_shown():
    assert "| `10` |" in _report("a.yaml", 'dsn: "host=db connect_timeout=10 password=S3cret"')
    assert "| `10` |" in _report(".env", "URL=postgres://db/app?connect_timeout=10&password=S3cret")


def test_report_says_that_a_value_is_held_back():
    report = _report(".env", "HEALTHCHECK_URL=https://hc-ping.com/a1b2", "HEALTHCHECK_URL=https://hc-ping.com/c3d4")
    assert "| not shown | not shown |" in report
    assert "*not shown*: " in report
    assert "*not shown*: " not in _report(".env", "TIMEOUT=5")


@pytest.mark.parametrize("value", [
    "30", "30s", '"1h30m"', "5m0s", "PT30S", "25%", "100r/s", "1:86400", "true", "[1, 2]", "{attempts: 3, backoff: 2s}",
    "error timeout http_502", "MAX_RETRIES", '"$(CLICKHOUSE_REPLICAS)"', "${AUTH_TIMEOUT:-5}", "var.db2_timeout + 5",
    '{{ default "240s" .Values.auth.timeout }}', "{{ .Values.x | default 10 }}",
])
def test_usual_value_is_shown(value):
    assert plain_value(value)


def test_name_of_a_credential():
    assert all(map(names_credential, ["DB_TIMEOUT_TOKEN", "poolSizeSecret", "RETRY_API_KEY", "RETRY_PASSWORD_2"]))
    assert not any(map(names_credential, ["token_timeout", "passwordResetTimeout", "rate_limit_per_token",
                                          "maxTokens", "passive_timeout", "keepalive_timeout"]))
