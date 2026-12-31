"""Pull request report: which reliability settings does this change set touch?

1. Compare both sides of the diff by setting name and value
   (:mod:`serviceatlas.update.settings`). Only configuration files are reported
   (:mod:`serviceatlas.scan.configfiles`), unless ``include_code`` is set.
2. List the files that import the files with a changed setting.
3. Only if a model is configured: ask it for a review of those changes.

Steps 1 and 2 use no model.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from serviceatlas.config import Config
from serviceatlas.graph.depgraph import build_graph
from serviceatlas.llm.client import LLMClient, get_client
from serviceatlas.llm.prompts import SYSTEM_PROMPT, reliability_impact_user_prompt
from serviceatlas.scan.paths import is_test
from serviceatlas.store import Chunk, MetadataStore
from serviceatlas.update.gitdiff import DiffResult
from serviceatlas.update.settings import SettingChange, changed_settings
from serviceatlas.wiki.citations import pack_sources, render_references, validate_citations

MAX_FILE_CHUNKS = 10
MAX_ROWS = 40
MAX_IMPORTERS = 8
MAX_VALUE = 60
HIDDEN = "not shown"
_LONG_TEXT = re.compile(r"""(["'])[^"']{20,}\1""")


def code(text: str, limit: int = MAX_VALUE) -> str:
    """Inline code that is safe in a Markdown table cell."""
    text = re.sub(r"\s+", " ", text)
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    # A backtick would end the code span and let the rest render as Markdown,
    # including @mentions.
    return f"`{text.replace('`', chr(39)).replace('|', chr(92) + '|')}`"


def _values(change: SettingChange) -> tuple[str, str]:
    """Before and after. Long values are cut to the part that differs."""
    before, after = (s.value if s else None for s in (change.before, change.after))
    hidden = not all(change.can_show(v) for v in (before, after) if v)
    # A long description would push the number out of sight.
    short = [_LONG_TEXT.sub(r"\1…\1", v) if v and len(v) > MAX_VALUE else v for v in (before, after)]
    if short[0] != short[1]:
        before, after = short
    if before and after and max(len(before), len(after)) > MAX_VALUE:
        same = len(os.path.commonprefix([before, after]))
        cut = max(0, same - 15)
        if cut:
            before, after = "…" + before[cut:], "…" + after[cut:]

    def show(value: str | None) -> str:
        if value is None:
            return "—"
        if hidden:
            return HIDDEN
        return code(value, MAX_VALUE) if value else "no default here"

    return show(before), show(after)


def reported_settings(diff: DiffResult, include_code: bool = False) -> tuple[list[SettingChange], int]:
    """The changes to report, and how many were left out because they are not in
    a configuration file."""
    changes = changed_settings(diff)
    shown = [c for c in changes if include_code or c.in_config]
    return shown, len(changes) - len(shown)


@dataclass
class ReliabilityImpactReport:
    changed_files: list[str]
    changes: list[SettingChange] = field(default_factory=list)
    importers: dict[str, list[str]] = field(default_factory=dict)
    left_out: int = 0     # changed settings that are not in a configuration file
    include_code: bool = False
    prose: str = ""       # written by the model; empty without one
    references: str = ""

    def _table(self) -> str:
        if not self.changes:
            where = "" if self.include_code else " in configuration files"
            return ("No changed timeout, retry, circuit breaker, health check, capacity, queue "
                    f"consumer or environment variable setting found{where}.")
        rows = ["| | Setting | Before | After | Where |", "|---|---|---|---|---|"]
        for c in self.changes[:MAX_ROWS]:
            before, after = _values(c)
            rows.append(
                f"| {c.action} | {c.kind}: {code(c.shown_name, 100)} | {before} | {after} "
                f"| {code(c.where, 160)}{' (old file)' if c.after is None else ''} |"
            )
        if len(self.changes) > MAX_ROWS:
            rows.append(f"\n{len(self.changes) - MAX_ROWS} more rows.")
        if any(f"| {HIDDEN} |" in row for row in rows):
            rows.append(f"\n*{HIDDEN}*: this is no plain number, duration or word, so it may hold a credential. See the diff.")
        return "\n".join(rows)

    def _importers(self) -> str:
        lines = []
        for path, users in sorted(self.importers.items()):
            shown = ", ".join(code(u, 160) for u in users[:MAX_IMPORTERS])
            more = f" and {len(users) - MAX_IMPORTERS} more" if len(users) > MAX_IMPORTERS else ""
            lines.append(f"- {code(path, 160)}: {shown}{more}")
        return "\n".join(lines)

    def render(self) -> str:
        parts = ["# Reliability settings changed", self._table()]
        if self.left_out:
            what = "1 changed setting" if self.left_out == 1 else f"{self.left_out} changed settings"
            parts.append(f"Not shown: {what} outside configuration files, such as in program code. To see "
                         f"{'it' if self.left_out == 1 else 'them'}, use `--include-code`, or "
                         "`include-code: true` in the GitHub Action.")
        if self.importers:
            parts.append(f"## Files that import the changed files\n\n{self._importers()}")
        if self.prose:
            parts.append(
                "## Review by the model\n\nWritten by a language model. The line references "
                f"exist; whether they support the text is for you to check.\n\n{self.prose.strip()}"
            )
            parts.append(f"### Sources\n\n{self.references}")
        parts.append(
            f"<sub>Changed files: {len(self.changed_files)}. Tests, docs, examples, lock files and CI "
            "config are left out. A value on another line than its name can be missed.</sub>"
        )
        return "\n\n".join(parts) + "\n"


class ImpactAnalyzer:
    def __init__(self, config: Config, store: MetadataStore, client: LLMClient | None = None,
                 use_model: bool = True, include_code: bool = False):
        self.config = config
        self.store = store
        self.include_code = include_code
        self.client = client or (get_client(config) if use_model else None)

    def analyze(self, diff: DiffResult) -> ReliabilityImpactReport:
        changes, left_out = reported_settings(diff, self.include_code)
        graph = build_graph(self.store, extra_paths=set(diff.changed_files))
        importers = {}
        for path in {c.path for c in changes}:
            users = sorted(u for u in graph.dependents_of(path) if not is_test(u))
            if users:
                importers[path] = users
        report = ReliabilityImpactReport(diff.changed_files, changes, importers, left_out, self.include_code)
        if self.client is not None and changes:
            report.prose, report.references = self._review(diff, report)
        return report

    def _review(self, diff: DiffResult, report: ReliabilityImpactReport) -> tuple[str, str]:
        # Changed lines first, then the code around them.
        lines = [
            Chunk(c.path, c.after.line, c.after.line, c.after.text)
            for c in report.changes if c.after is not None
        ]
        touched = {path: diff.added_lines(path) for path in diff.changed_files}
        around = [
            chunk for chunk in self.store.get_chunks()
            if any(chunk.start_line <= n <= chunk.end_line for n in touched.get(chunk.path, ()))
        ]
        packet = pack_sources(lines + around[:MAX_FILE_CHUNKS])
        user = reliability_impact_user_prompt(
            diff_summary=diff.summary,
            settings_block=report._table(),
            importers=report._importers(),
            sources_block=packet.render(),
        )
        result = validate_citations(self.client.complete(SYSTEM_PROMPT, user), packet, self.config.root)
        return result.text, render_references(result.valid_ids, packet)
