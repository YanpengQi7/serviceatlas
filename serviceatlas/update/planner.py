"""Map changed files to the SRE docs they affect.

Classification is heuristic and deterministic: extension/name signals plus a
light content scan (reusing :mod:`serviceatlas.scan.extract`) for routes and
external systems. Returns the set of doc *names* (spec keys) to regenerate.
"""

from __future__ import annotations

from pathlib import Path

from serviceatlas.scan.extract import detect_language, extract
from serviceatlas.scan.reliability import extract_signals
from serviceatlas.scan.scanner import is_supported

ALL_PAGES = {
    "service-overview",
    "dependencies",
    "runbook",
    "observability",
}

_OBS_HINTS = ("metric", "prometheus", "grafana", "dashboard", "alert", "otel",
              "telemetry", "tracing", "logging", "logger")

_CONFIG_EXTS = (".yml", ".yaml", ".json", ".toml", ".tf", ".tfvars")
_CODE_EXTS = (".py", ".ts", ".tsx", ".js", ".jsx", ".java", ".go")
_ENTRYPOINT_HINTS = ("main", "app", "server", "router", "route", "controller", "api", "index", "handler")
_RISK_HINTS = ("error", "except", "retry", "timeout", "raise", "panic", "fail", "circuit")


class UpdatePlanner:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def affected_pages(self, changed_files: list[str]) -> set[str]:
        pages: set[str] = set()
        for rel in changed_files:
            pages |= self._pages_for(rel)
        return pages

    def _pages_for(self, rel: str) -> set[str]:
        p = Path(rel)
        name = p.name
        stem = p.stem.lower()
        lower = rel.lower()
        pages: set[str] = set()

        is_config = name.startswith("Dockerfile") or lower.endswith(_CONFIG_EXTS) or "config" in lower
        is_code = lower.endswith(_CODE_EXTS)

        # Config / deployment / infra changes affect dependencies + runbook.
        if is_config:
            pages |= {"dependencies", "runbook"}
        if name.startswith("Dockerfile") or "deploy" in lower or "docker" in lower or "k8s" in lower:
            pages |= {"dependencies", "runbook"}

        if is_code:
            # Any code change can shift the operator-facing overview + deps.
            pages |= {"service-overview", "dependencies"}
            # Entrypoint-ish files matter most to the overview. Match the stem
            # (not the whole path) so a directory named "app/" isn't a match.
            if any(h in stem for h in _ENTRYPOINT_HINTS):
                pages.add("service-overview")

        if any(h in lower for h in _OBS_HINTS):
            pages.add("observability")

        pages |= self._content_pages(rel)
        return pages

    def _content_pages(self, rel: str) -> set[str]:
        abs_path = self.root / rel
        if not abs_path.is_file() or not is_supported(abs_path.name):
            return set()
        try:
            content = abs_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return set()

        pages: set[str] = set()
        language = detect_language(abs_path.name)
        ex = extract(content, language)
        if ex.routes:
            pages.add("service-overview")
        if ex.systems:
            pages |= {"dependencies", "runbook"}
        low = content.lower()
        if any(h in low for h in _RISK_HINTS):
            pages.add("runbook")

        # Observability signals in the changed file -> observability doc.
        obs_kinds = {"metric", "log", "trace", "alert_rule", "dashboard"}
        if any(s.kind in obs_kinds for s in extract_signals(content, language, rel)):
            pages.add("observability")
        return pages
