"""Write the generated docs from stored chunks, graph and signals."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from serviceatlas.config import Config
from serviceatlas.graph.depgraph import Graph, build_graph
from serviceatlas.llm.client import LLMClient, get_client
from serviceatlas.llm.prompts import (
    PAGE_SPEC_BY_NAME,
    PAGE_SPECS,
    SYSTEM_PROMPT,
    PageSpec,
    page_user_prompt,
)
from serviceatlas.store import Chunk, MetadataStore
from serviceatlas.textscore import score
from serviceatlas.wiki import markers
from serviceatlas.wiki.citations import (
    pack_sources,
    render_references,
    validate_citations,
)

MAX_CHUNKS_PER_PAGE = 18

# Pages that hold something without a model.
COMPUTED_PAGES = ("dependencies", "observability")


class DocExistsError(RuntimeError):
    """A file we did not write is in the way."""


@dataclass
class PageResult:
    name: str
    filename: str
    path: Path
    written: bool
    valid_citations: int
    invalid_citations: int


def select_chunks(spec: PageSpec, chunks: list[Chunk]) -> list[Chunk]:
    """Pick the most relevant chunks for a page using keyword scoring."""
    terms = set(spec.keywords)
    scored = [
        (score(terms, c.content, c.path), c) for c in chunks
    ]
    scored = [(s, c) for s, c in scored if s > 0]
    scored.sort(key=lambda sc: sc[0], reverse=True)
    selected = [c for _s, c in scored[:MAX_CHUNKS_PER_PAGE]]
    # Fallback: if nothing matched, take the first few chunks so the page still
    # has some grounding rather than being empty.
    if not selected:
        selected = chunks[:MAX_CHUNKS_PER_PAGE]
    return selected


class WikiCompiler:
    """Generates wiki pages, validating citations and preserving human edits."""

    def __init__(self, config: Config, store: MetadataStore, client: LLMClient | None = None,
                 dry_run: bool = False):
        self.config = config
        self.store = store
        self.dry_run = dry_run
        self.client = client or (None if dry_run else get_client(config))

    def _extra_context(self, spec: PageSpec, graph: Graph) -> str:
        """Model context: dependency graph for all docs, signals for ops docs."""
        parts = ["Dependency graph:\n" + graph.to_markdown()]
        if spec.name in ("runbook", "dependencies", "observability"):
            signals_md = self._signals_context()
            if signals_md:
                parts.append(signals_md)
        if spec.name == "observability":
            parts.append("Observability coverage (deterministic):\n" + self._coverage().to_markdown())
        return "\n\n".join(parts)

    def _coverage(self):
        from serviceatlas.observability import coverage_from_store

        return coverage_from_store(self.store)

    def _signals_context(self) -> str:
        signals = self.store.get_signals()
        if not signals:
            return ""
        by_kind: dict[str, list[str]] = {}
        for s in signals:
            by_kind.setdefault(s.kind, []).append(s.ref)
        lines = ["Reliability signals detected (kind: count — example locations):"]
        for kind in sorted(by_kind):
            refs = by_kind[kind]
            examples = ", ".join(refs[:4])
            lines.append(f"- {kind}: {len(refs)} — {examples}")
        return "\n".join(lines)

    def build_page(self, spec: PageSpec, chunks: list[Chunk], graph: Graph) -> PageResult:
        selected = select_chunks(spec, chunks)
        packet = pack_sources(selected)
        sources_block = packet.render()
        user = page_user_prompt(spec, sources_block, self._extra_context(spec, graph))

        out_path = self.config.docs_dir / spec.filename

        if self.dry_run:
            print(f"{spec.filename}: {len(selected)} source chunks -> {out_path}")
            return PageResult(spec.name, spec.filename, out_path, False, 0, 0)

        sections: list[str] = []
        valid = invalid = 0
        if self.client is not None:
            result = validate_citations(
                self.client.complete(SYSTEM_PROMPT, user), packet, self.config.root
            )
            valid, invalid = len(result.valid_ids), len(result.invalid_ids)
            sections.append(result.text.strip())
        sections += self._facts(spec, graph)
        if self.client is not None:
            sections.append(f"## Source References\n{render_references(result.valid_ids, packet)}")

        self._write(out_path, spec.title, "\n\n".join(sections))
        return PageResult(
            name=spec.name,
            filename=spec.filename,
            path=out_path,
            written=True,
            valid_citations=valid,
            invalid_citations=invalid,
        )

    def _facts(self, spec: PageSpec, graph: Graph) -> list[str]:
        """Sections that are computed, not written by a model."""
        if spec.name == "observability":
            return ["## Coverage\n" + self._coverage().to_markdown()]
        if spec.name == "dependencies":
            return ["## Found in the code\n" + graph.to_markdown()]
        return []

    def _write(self, out_path: Path, title: str, body: str) -> None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.exists():
            existing = out_path.read_text(encoding="utf-8")
            if markers.has_markers(existing):
                out_path.write_text(markers.replace_generated(existing, body), encoding="utf-8")
                return
            raise DocExistsError(
                f"{out_path} exists and has no ServiceAtlas markers, so it is not overwritten. "
                "Move or delete it first."
            )
        out_path.write_text(markers.full_page(title, body), encoding="utf-8")

    def build(self, only: list[str] | None = None) -> list[PageResult]:
        """Build all pages, or only the named ones (by spec name).

        Without a model, only the pages in :data:`COMPUTED_PAGES` have content.
        """
        chunks = self.store.get_chunks()
        graph = build_graph(self.store)
        specs = PAGE_SPECS if only is None else [PAGE_SPEC_BY_NAME[n] for n in only]
        if self.client is None and not self.dry_run:
            specs = [s for s in specs if s.name in COMPUTED_PAGES]
        return [self.build_page(spec, chunks, graph) for spec in specs]
