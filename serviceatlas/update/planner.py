"""Map changed files to the generated docs they affect, by name and by what is in them."""

from __future__ import annotations

from pathlib import Path

from serviceatlas.scan.extract import detect_language, extract
from serviceatlas.scan.reliability import extract_signals
from serviceatlas.scan.scanner import is_supported

_OBS_HINTS = ("metric", "prometheus", "grafana", "dashboard", "alert", "otel",
              "telemetry", "tracing", "logging", "logger")

_CONFIG_EXTS = (".yml", ".yaml", ".json", ".toml", ".tf", ".tfvars")
_CODE_EXTS = (".py", ".ts", ".tsx", ".js", ".jsx", ".java", ".go")


class UpdatePlanner:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def affected_pages(self, changed_files: list[str]) -> set[str]:
        pages: set[str] = set()
        for rel in changed_files:
            pages |= self._pages_for(rel)
        return pages

    def _pages_for(self, rel: str) -> set[str]:
        name = Path(rel).name
        lower = rel.lower()
        pages: set[str] = set()
        if (name.startswith("Dockerfile") or lower.endswith(_CONFIG_EXTS + _CODE_EXTS)
                or any(h in lower for h in ("config", "deploy", "docker", "k8s"))):
            pages.add("dependencies")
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
        if extract(content, language).systems:
            pages.add("dependencies")

        # Observability signals in the changed file -> observability doc.
        obs_kinds = {"metric", "log", "trace", "alert_rule", "dashboard"}
        if any(s.kind in obs_kinds for s in extract_signals(content, language, rel)):
            pages.add("observability")
        return pages
