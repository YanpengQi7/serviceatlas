"""Observability Gap Analyzer.

Deterministically summarises which observability signals are present in the
codebase and which appear to be missing. Coverage is derived from the located
reliability/observability signals already in the store, so every "Found" item
carries real ``file:line`` references and "Missing" means we found no evidence.

This is conservative by construction: it reports *absence of evidence*, not
proof of absence — the LLM layer is told to frame missing items as likely gaps,
not certainties.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from serviceatlas.scan.reliability import (
    ALERT_RULE,
    DASHBOARD,
    HEALTH_CHECK,
    LOG,
    METRIC,
    TRACE,
)
from serviceatlas.store import MetadataStore, Signal

# Ordered categories the analyzer checks, mapped to the signal kind that proves
# their presence and a human label.
CATEGORIES: list[tuple[str, str]] = [
    (HEALTH_CHECK, "Health checks"),
    (METRIC, "Metrics"),
    (LOG, "Structured logging"),
    (TRACE, "Tracing / spans"),
    (ALERT_RULE, "Alert rules"),
    (DASHBOARD, "Dashboards"),
]

MAX_EXAMPLES = 4


@dataclass
class CategoryCoverage:
    kind: str
    label: str
    refs: list[str] = field(default_factory=list)

    @property
    def present(self) -> bool:
        return bool(self.refs)

    @property
    def count(self) -> int:
        return len(self.refs)


@dataclass
class ObservabilityCoverage:
    categories: list[CategoryCoverage]

    @property
    def found(self) -> list[CategoryCoverage]:
        return [c for c in self.categories if c.present]

    @property
    def missing(self) -> list[CategoryCoverage]:
        return [c for c in self.categories if not c.present]

    def to_markdown(self) -> str:
        lines = ["### Coverage", "", "| Category | Status | Evidence |", "|----------|--------|----------|"]
        for c in self.categories:
            if c.present:
                examples = ", ".join(f"`{r}`" for r in c.refs[:MAX_EXAMPLES])
                extra = f" (+{c.count - MAX_EXAMPLES} more)" if c.count > MAX_EXAMPLES else ""
                lines.append(f"| {c.label} | ✅ Found ({c.count}) | {examples}{extra} |")
            else:
                lines.append(f"| {c.label} | ⚠️ Not found | — |")
        return "\n".join(lines)


def analyze_coverage(signals: list[Signal]) -> ObservabilityCoverage:
    """Group signals by observability category into a coverage report."""
    by_kind: dict[str, list[str]] = {}
    for s in signals:
        by_kind.setdefault(s.kind, []).append(s.ref)

    categories = [
        CategoryCoverage(kind=kind, label=label, refs=by_kind.get(kind, []))
        for kind, label in CATEGORIES
    ]
    return ObservabilityCoverage(categories=categories)


def coverage_from_store(store: MetadataStore) -> ObservabilityCoverage:
    return analyze_coverage(store.get_signals())
