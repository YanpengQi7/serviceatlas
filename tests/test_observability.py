from serviceatlas.observability import analyze_coverage
from serviceatlas.scan.reliability import extract_signals
from serviceatlas.store import Signal


def _sig(kind: str) -> Signal:
    return Signal(path="f.py", kind=kind, detail="x", start_line=1, end_line=1)


def test_coverage_found_and_missing():
    cov = analyze_coverage([_sig("metric"), _sig("log"), _sig("health_check")])
    found = {c.kind for c in cov.found}
    missing = {c.kind for c in cov.missing}
    assert {"metric", "log", "health_check"} <= found
    assert {"trace", "alert_rule", "dashboard"} <= missing


def test_coverage_markdown_has_statuses():
    cov = analyze_coverage([_sig("metric")])
    md = cov.to_markdown()
    assert "Metrics" in md
    assert "Found" in md
    assert "Not found" in md  # for the missing categories


def test_extract_observability_signals():
    content = (
        "import logging\n"
        "logger = logging.getLogger(__name__)\n"
        "from prometheus_client import Counter\n"
        "requests_total = Counter('requests_total', 'n')\n"
        "logger.info('started')\n"
    )
    sigs = extract_signals(content, "python", "m.py")
    kinds = {s.kind for s in sigs}
    assert "metric" in kinds
    assert "log" in kinds


def test_alert_rule_detection():
    content = "groups:\n  - name: x\n    rules:\n      - alert: HighErrorRate\n        expr: rate(errors[5m]) > 1\n"
    sigs = extract_signals(content, "yaml", "alerts.yaml")
    assert any(s.kind == "alert_rule" for s in sigs)
