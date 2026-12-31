"""Find lines that carry reliability or observability code, with line numbers.

Used for the generated docs: the coverage table and the evidence handed to the
model. It is pattern matching on single lines, so it can miss things and it can
be wrong; every result carries the line so a reader can check. The pull request
report does not use this, see :mod:`serviceatlas.update.settings`.
"""

from __future__ import annotations

import re

from serviceatlas.scan.paths import is_service_file
from serviceatlas.store import Signal

RETRY = "retry"
TIMEOUT = "timeout"
CIRCUIT_BREAKER = "circuit_breaker"
ENV_VAR = "env_var"
FEATURE_FLAG = "feature_flag"
HEALTH_CHECK = "health_check"
QUEUE_CONSUMER = "queue_consumer"
EXTERNAL_HTTP = "external_http"
METRIC = "metric"
LOG = "log"
TRACE = "trace"
ALERT_RULE = "alert_rule"
DASHBOARD = "dashboard"

CODE = frozenset({"python", "typescript", "javascript", "java", "go"})
BACKEND = frozenset({"python", "java", "go"})
CONFIG = frozenset({"yaml", "json", "toml", "terraform", "dockerfile"})
ALL = CODE | CONFIG

# (kind, languages it applies to, pattern). Matched per line.
_PATTERNS: list[tuple[str, frozenset[str], re.Pattern[str]]] = [
    (TIMEOUT, ALL, re.compile(
        r"(?<!set)(?<!clear)time_?out(?!\w*(error|exception|expired))|deadline", re.I)),
    (RETRY, ALL, re.compile(r"retr(y|ies)|back_?off|max[_-]?attempts", re.I)),
    (CIRCUIT_BREAKER, ALL, re.compile(
        r"circuit[_-]?breaker|hystrix|resilience4j|pybreaker|gobreaker|opossum", re.I)),
    (ENV_VAR, CODE, re.compile(r"os\.environ|getenv\(|os\.LookupEnv|process\.env", re.I)),
    (FEATURE_FLAG, ALL, re.compile(
        r"feature[_-]?flag|launchdarkly|unleash|flagsmith|\bflipper\b|ld_client", re.I)),
    (HEALTH_CHECK, ALL, re.compile(
        r"/healthz|/readyz|/livez|/health\b|livenessProbe|readinessProbe|startupProbe|health_?check", re.I)),
    (QUEUE_CONSUMER, CODE, re.compile(
        r"basic_consume|start_consuming|KafkaConsumer|receive_message|@app\.task|@shared_task|@celery", re.I)),
    (EXTERNAL_HTTP, CODE, re.compile(
        r"\brequests\.(get|post|put|delete|patch|request|Session)\b|\bhttpx\.|\baxios\b|\bfetch\("
        r"|http\.(Client|Get|Post)\b|urllib\.request|\bHttpClient\b")),
    (METRIC, ALL, re.compile(
        r"prometheus|statsd|datadog|micrometer|metric\.(NewMeterProvider|Must)|get_meter\(|getMeter\(", re.I)),
    (METRIC, BACKEND, re.compile(r"\.(observe|inc)\(")),
    (LOG, CODE, re.compile(
        r"logging\.|\blog(ger)?\.(info|warn|warning|error|debug|exception|fatal|print)|getLogger"
        r"|structlog|loguru|console\.(log|error|warn)|\bslog\.|\bzap\.|logrus", re.I)),
    (TRACE, ALL, re.compile(
        r"opentelemetry|start_span|startSpan|start_as_current_span|\btracer\.|jaeger|zipkin", re.I)),
    (ALERT_RULE, frozenset({"yaml"}), re.compile(r"kind:\s*PrometheusRule|^\s*-\s*alert:\s*\S")),
    (DASHBOARD, frozenset({"json"}), re.compile(r'"gridPos"|"dashboardUid"')),
]

_COMMENT = {
    "python": ("#",), "yaml": ("#",), "toml": ("#",), "dockerfile": ("#",),
    "terraform": ("#", "//", "/*", "*"), "json": ("//", "/*"),
    "ini": ("#", ";", "!"), "conf": ("#", ";"),
    "go": ("//", "/*", "*"), "java": ("//", "/*", "*"),
    "javascript": ("//", "/*", "*"), "typescript": ("//", "/*", "*"),
}


def is_comment(line: str, language: str) -> bool:
    """True if the whole line is a comment."""
    return line.lstrip().startswith(_COMMENT.get(language, ("\0",)))


def extract_signals(content: str, language: str, path: str) -> list[Signal]:
    """Return located signals. Tests, lock files and CI config are left out."""
    if language not in ALL or not is_service_file(path):
        return []
    signals: list[Signal] = []
    for number, line in enumerate(content.split("\n"), start=1):
        if not line.strip() or len(line) > 400 or is_comment(line, language):
            continue
        kinds = {kind for kind, langs, pattern in _PATTERNS if language in langs and pattern.search(line)}
        signals += [Signal(path, kind, line.strip()[:200], number, number) for kind in sorted(kinds)]
    return signals
