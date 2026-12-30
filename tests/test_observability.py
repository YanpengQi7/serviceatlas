from serviceatlas.observability import analyze_coverage
from serviceatlas.store import Signal


def test_coverage_found_and_missing():
    signals = [Signal("f.py", kind, "x", i, i) for i, kind in enumerate(["metric", "log", "log"], 1)]
    md = analyze_coverage(signals).to_markdown()
    assert "| Metrics | Found (1) | `f.py:1` |" in md
    assert "| Logging | Found (2) |" in md
    assert "| Alert rules | Not found | — |" in md
