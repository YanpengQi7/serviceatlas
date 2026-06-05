"""PR Reliability Impact — the flagship ServiceAtlas analysis.

Pipeline:

1. Re-scan changed files so signals/deps reflect the working tree.
2. Intersect each file's reliability signals with the diff's changed line ranges
   -> the *reliability-sensitive changes* (deterministic, line-accurate).
3. Compute blast radius from the dependency graph (who imports the changed files).
4. Ask the LLM to reason about risk, grounded in those signals + sources, with
   validated citations.

The deterministic parts (sensitive areas, blast radius) never hallucinate; the
LLM only adds reasoning on top of evidence it is handed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from serviceatlas.config import Config
from serviceatlas.graph.depgraph import build_graph
from serviceatlas.llm.client import LLMClient, get_client
from serviceatlas.llm.prompts import SYSTEM_PROMPT, reliability_impact_user_prompt
from serviceatlas.store import Chunk, MetadataStore, Signal
from serviceatlas.update.gitdiff import DiffResult
from serviceatlas.wiki import markers
from serviceatlas.wiki.citations import pack_sources, render_references, validate_citations

# Human-readable labels for signal kinds.
KIND_LABELS = {
    "retry": "Retry / backoff",
    "timeout": "Timeout / deadline",
    "circuit_breaker": "Circuit breaker",
    "env_var": "Environment variable",
    "feature_flag": "Feature flag",
    "health_check": "Health check",
    "critical_path": "Critical path (auth/payment/checkout)",
    "queue_consumer": "Queue consumer",
    "external_http": "External HTTP dependency",
    "error_handling": "Error handling",
    "metric": "Metric / instrumentation",
    "log": "Logging",
    "trace": "Tracing / span",
    "alert_rule": "Alert rule",
    "dashboard": "Dashboard",
}

MAX_FILE_CHUNKS = 10


@dataclass
class ReliabilityImpactReport:
    prose: str                                   # LLM-written sections
    references: str                              # validated citations
    changed_files: list[str]
    sensitive: list[Signal] = field(default_factory=list)
    blast_radius: dict[str, list[str]] = field(default_factory=dict)

    @property
    def sensitive_count(self) -> int:
        return len(self.sensitive)

    def _sensitive_table(self) -> str:
        if not self.sensitive:
            return "_No reliability-sensitive lines changed by this PR._"
        rows = ["| Area | Changed line | Location |", "|------|-------------|----------|"]
        for s in self.sensitive:
            label = KIND_LABELS.get(s.kind, s.kind)
            detail = s.detail.replace("|", "\\|")[:80]
            rows.append(f"| {label} | `{detail}` | `{s.ref}` |")
        return "\n".join(rows)

    def _blast_radius(self) -> str:
        if not any(self.blast_radius.values()):
            return "_No internal dependents detected for the changed files._"
        lines = []
        for path, dependents in sorted(self.blast_radius.items()):
            if dependents:
                lines.append(f"- `{path}` is imported by: {', '.join(f'`{d}`' for d in dependents)}")
        return "\n".join(lines) if lines else "_No internal dependents detected._"

    def _changed_files(self) -> str:
        return "\n".join(f"- `{f}`" for f in self.changed_files) or "_None_"

    def render(self) -> str:
        return (
            "# PR Reliability Impact Report\n\n"
            f"{markers.START}\n"
            f"{self.prose.strip()}\n\n"
            f"## Changed Reliability-Sensitive Areas\n{self._sensitive_table()}\n\n"
            f"## Blast Radius\n{self._blast_radius()}\n\n"
            f"## Changed Files\n{self._changed_files()}\n\n"
            f"## Sources\n{self.references}\n"
            f"{markers.END}\n"
        )


def _signal_to_chunk(s: Signal) -> Chunk:
    return Chunk(path=s.path, start_line=s.start_line, end_line=s.end_line, content=s.detail)


class ImpactAnalyzer:
    def __init__(self, config: Config, store: MetadataStore, client: LLMClient | None = None,
                 dry_run: bool = False):
        self.config = config
        self.store = store
        self.dry_run = dry_run
        self.client = client or get_client(config, dry_run=dry_run)

    def analyze(self, diff: DiffResult) -> ReliabilityImpactReport:
        changed = set(diff.changed_files)

        # 1. Reliability-sensitive changes: signals on changed lines.
        sensitive = self._sensitive_signals(diff)

        # 2. Blast radius from the dependency graph.
        graph = build_graph(self.store)
        blast_radius = {
            path: sorted(graph.dependents_of(path)) for path in diff.changed_files
        }

        # 3. Build a citation packet: sensitive signal lines first (precise),
        #    then a few chunks from changed files for context.
        sources: list[Chunk] = [_signal_to_chunk(s) for s in sensitive]
        file_chunks = [c for c in self.store.get_chunks() if c.path in changed]
        sources.extend(file_chunks[:MAX_FILE_CHUNKS])
        packet = pack_sources(sources)

        signals_block = "\n".join(
            f"[{src.sid}] {KIND_LABELS.get(sig.kind, sig.kind)} @ {sig.ref}: {sig.detail}"
            for src, sig in zip(packet.sources, sensitive, strict=False)
        )
        blast_block = "\n".join(
            f"{path} <- {', '.join(deps)}" for path, deps in blast_radius.items() if deps
        )

        user = reliability_impact_user_prompt(
            diff_summary=diff.summary,
            signals_block=signals_block,
            blast_radius=blast_block,
            graph_context=graph.to_markdown(),
            sources_block=packet.render(),
        )

        raw = self.client.complete(SYSTEM_PROMPT, user)
        result = validate_citations(raw, packet, self.config.root)
        references = render_references(result.valid_ids, packet)

        return ReliabilityImpactReport(
            prose=result.text,
            references=references,
            changed_files=diff.changed_files,
            sensitive=sensitive,
            blast_radius=blast_radius,
        )

    def _sensitive_signals(self, diff: DiffResult) -> list[Signal]:
        """Signals whose lines fall inside the diff's changed hunks.

        If the diff has no parsed hunks for a changed file (e.g. a brand-new
        file), fall back to treating all of that file's signals as in-scope.
        """
        out: list[Signal] = []
        for path in diff.changed_files:
            file_signals = self.store.get_signals([path])
            has_hunks = bool(diff.hunks_for(path))
            for sig in file_signals:
                if not has_hunks or diff.line_changed(path, sig.start_line, sig.end_line):
                    out.append(sig)
        return out
