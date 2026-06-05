"""Reliability signal extraction — the SRE-specific layer.

Detects reliability-sensitive constructs (retries, timeouts, circuit breakers,
env vars, feature flags, health checks, critical paths, queue consumers,
external HTTP calls, error handling) line-by-line so each signal carries a
``file:Lstart-Lend`` location for citation.

Heuristic and regex-based by design — accuracy comes from grounding every signal
in a real line, not from perfect parsing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Signal kinds (stable identifiers used across the store, planner, and prompts).
RETRY = "retry"
TIMEOUT = "timeout"
CIRCUIT_BREAKER = "circuit_breaker"
ENV_VAR = "env_var"
FEATURE_FLAG = "feature_flag"
HEALTH_CHECK = "health_check"
CRITICAL_PATH = "critical_path"
QUEUE_CONSUMER = "queue_consumer"
EXTERNAL_HTTP = "external_http"
ERROR_HANDLING = "error_handling"

# Observability signal kinds (consumed by the Observability Gap Analyzer).
METRIC = "metric"
LOG = "log"
TRACE = "trace"
ALERT_RULE = "alert_rule"
DASHBOARD = "dashboard"

# Each entry: (kind, compiled regex). Matched per line.
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (RETRY, re.compile(r"\b(retry|retries|max[_-]?attempts|max[_-]?retries|backoff|exponential)\b", re.I)),
    (TIMEOUT, re.compile(r"\b(timeout|deadline|read[_-]?timeout|connect[_-]?timeout|setTimeout|time\.Duration)\b", re.I)),
    (CIRCUIT_BREAKER, re.compile(r"\b(circuit[_\s-]?breaker|hystrix|resilience4j|pybreaker|gobreaker|opossum)\b", re.I)),
    (ENV_VAR, re.compile(r"(os\.environ|os\.getenv|process\.env|System\.getenv|getenv\()", re.I)),
    (FEATURE_FLAG, re.compile(r"\b(feature[_\s-]?flag|launchdarkly|unleash|flagsmith|flipper|ld_client|is_enabled)\b", re.I)),
    (HEALTH_CHECK, re.compile(r"(/healthz|/readyz|/livez|/health\b|liveness|readiness|health[_-]?check)", re.I)),
    # Letter-boundaries (not \b) so identifiers like `charge_payment` match while
    # `border`/`authorize` do not.
    (CRITICAL_PATH, re.compile(r"(?<![A-Za-z])(payment|checkout|billing|charge|refund|auth|login|password|token|order)(?![A-Za-z])", re.I)),
    (QUEUE_CONSUMER, re.compile(r"\b(basic_consume|start_consuming|on_message|KafkaConsumer|receive_message|@app\.task|@celery|subscribe)\b", re.I)),
    (EXTERNAL_HTTP, re.compile(r"\b(requests\.(get|post|put|delete|patch)|httpx\.|axios\.|fetch\(|http\.Client|urllib\.request|HttpClient)\b", re.I)),
    (ERROR_HANDLING, re.compile(r"\b(try:|except\b|catch\s*\(|recover\(\)|raise\b|throw\b|panic\()", re.I)),
    # --- observability ---
    (METRIC, re.compile(r"(prometheus|statsd|datadog|dogstatsd|Counter\(|Gauge\(|Histogram\(|Summary\(|\.observe\(|\.inc\(|metrics?\.|meter\.|otel.*metric)", re.I)),
    (LOG, re.compile(r"(logging\.|logger\.|getLogger|structlog|loguru|log\.(info|warn|warning|error|debug)|console\.(log|error|warn)|slog\.|zap\.)", re.I)),
    (TRACE, re.compile(r"(opentelemetry|start_span|start_as_current_span|tracer\.|\.span\(|\bspan\.|\btrace\.|jaeger|zipkin|@traced)", re.I)),
    (ALERT_RULE, re.compile(r"(PrometheusRule|alertmanager|^\s*-?\s*alert:\s|^\s*expr:\s|pagerduty|opsgenie)", re.I)),
    (DASHBOARD, re.compile(r"\b(grafana|\"panels\"|\"datasource\"|dashboardUid|\"gridPos\")", re.I)),
]

# Cap signals per (kind) per file to keep noise down.
_MAX_PER_KIND = 6


@dataclass
class Signal:
    """A reliability-relevant construct located at a line range."""

    path: str
    kind: str
    detail: str       # the matched line, trimmed
    start_line: int
    end_line: int


# Languages worth scanning for reliability signals (skip pure docs).
_SCANNABLE = {
    "python", "typescript", "javascript", "java", "go",
    "yaml", "json", "toml", "terraform", "dockerfile",
}


def extract_signals(content: str, language: str, path: str) -> list[Signal]:
    """Scan ``content`` line by line and return located reliability signals."""
    if language not in _SCANNABLE:
        return []

    counts: dict[str, int] = {}
    signals: list[Signal] = []
    for i, line in enumerate(content.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or len(stripped) > 400:
            continue
        for kind, pat in _PATTERNS:
            if counts.get(kind, 0) >= _MAX_PER_KIND:
                continue
            if pat.search(line):
                counts[kind] = counts.get(kind, 0) + 1
                signals.append(
                    Signal(
                        path=path,
                        kind=kind,
                        detail=stripped[:200],
                        start_line=i,
                        end_line=i,
                    )
                )
                break  # one signal per line keeps locations crisp
    return signals
