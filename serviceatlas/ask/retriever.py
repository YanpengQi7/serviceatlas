"""WikiRetriever — wiki-first retrieval with a source-chunk fallback.

Answers should come primarily from the compiled wiki. We score wiki page
sections against the question first; only when wiki evidence is thin do we pull
in raw source chunks as supporting evidence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from serviceatlas.store import Chunk, MetadataStore
from serviceatlas.textscore import score, tokenize

# Below this best-section score we consider wiki evidence "thin" and reach for
# source chunks as well.
WIKI_EVIDENCE_THRESHOLD = 6.0
MAX_WIKI_SECTIONS = 5
MAX_FALLBACK_CHUNKS = 8


@dataclass
class WikiSection:
    page: str       # filename, e.g. "architecture.md"
    heading: str
    text: str
    score: float


@dataclass
class RetrievalResult:
    sections: list[WikiSection] = field(default_factory=list)
    chunks: list[Chunk] = field(default_factory=list)
    used_fallback: bool = False

    @property
    def wiki_context(self) -> str:
        if not self.sections:
            return ""
        blocks = [f"### {s.page} — {s.heading}\n{s.text}" for s in self.sections]
        return "\n\n".join(blocks)


def _split_sections(page_name: str, text: str) -> list[tuple[str, str]]:
    """Split a markdown page into (heading, body) pairs on ## headings."""
    sections: list[tuple[str, str]] = []
    current_heading = "(intro)"
    current: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            if current:
                sections.append((current_heading, "\n".join(current).strip()))
            current_heading = line[3:].strip()
            current = []
        else:
            current.append(line)
    if current:
        sections.append((current_heading, "\n".join(current).strip()))
    return [(h, b) for h, b in sections if b]


class WikiRetriever:
    def __init__(self, wiki_dir: Path, store: MetadataStore):
        self.wiki_dir = Path(wiki_dir)
        self.store = store

    def _load_sections(self) -> list[tuple[str, str, str]]:
        out: list[tuple[str, str, str]] = []
        if not self.wiki_dir.is_dir():
            return out
        for md in sorted(self.wiki_dir.glob("*.md")):
            text = md.read_text(encoding="utf-8", errors="replace")
            for heading, body in _split_sections(md.name, text):
                out.append((md.name, heading, body))
        return out

    def retrieve(self, question: str) -> RetrievalResult:
        terms = set(tokenize(question))

        # 1. Score wiki sections.
        scored_sections = [
            WikiSection(page, heading, body, score(terms, body, page))
            for page, heading, body in self._load_sections()
        ]
        scored_sections = [s for s in scored_sections if s.score > 0]
        scored_sections.sort(key=lambda s: s.score, reverse=True)
        top_sections = scored_sections[:MAX_WIKI_SECTIONS]

        best = top_sections[0].score if top_sections else 0.0
        result = RetrievalResult(sections=top_sections)

        # 2. Fallback to source chunks when wiki evidence is thin.
        if best < WIKI_EVIDENCE_THRESHOLD:
            result.used_fallback = True
            chunks = self.store.get_chunks()
            scored_chunks = [(score(terms, c.content, c.path), c) for c in chunks]
            scored_chunks = [(s, c) for s, c in scored_chunks if s > 0]
            scored_chunks.sort(key=lambda sc: sc[0], reverse=True)
            result.chunks = [c for _s, c in scored_chunks[:MAX_FALLBACK_CHUNKS]]

        return result
