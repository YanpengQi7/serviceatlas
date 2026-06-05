"""Source packing and citation validation.

The contract: every chunk handed to the LLM is given a stable ID (``[S1]``,
``[S2]``, ...). The model may cite **only** those IDs. After generation we
validate each cited ID — it must map to a real chunk, whose path exists, with a
valid line range. Invalid citations are stripped, never invented.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from serviceatlas.store import Chunk

_CITATION_RE = re.compile(r"\[S(\d+)\]")


@dataclass
class Source:
    """A chunk paired with its citation ID."""

    sid: str  # e.g. "S1"
    chunk: Chunk

    @property
    def ref(self) -> str:
        return f"{self.chunk.path}:L{self.chunk.start_line}-L{self.chunk.end_line}"


@dataclass
class SourcePacket:
    """An ordered set of sources plus a rendered text block for the prompt."""

    sources: list[Source]

    @property
    def by_id(self) -> dict[str, Source]:
        return {s.sid: s for s in self.sources}

    def render(self, max_chars_per_chunk: int = 2000) -> str:
        """Render sources as ``[S1] path:Lx-Ly\\n<content>`` blocks."""
        blocks: list[str] = []
        for s in self.sources:
            body = s.chunk.content
            if len(body) > max_chars_per_chunk:
                body = body[:max_chars_per_chunk] + "\n... (truncated)"
            blocks.append(f"[{s.sid}] {s.ref}\n{body}")
        return "\n\n".join(blocks)


def pack_sources(chunks: list[Chunk]) -> SourcePacket:
    """Assign sequential IDs to chunks and build a :class:`SourcePacket`."""
    sources = [Source(sid=f"S{i + 1}", chunk=c) for i, c in enumerate(chunks)]
    return SourcePacket(sources=sources)


@dataclass
class CitationResult:
    """Outcome of validating citations in generated text."""

    text: str  # text with invalid citations stripped
    valid_ids: list[str]  # citation IDs that passed validation (in first-seen order)
    invalid_ids: list[str]  # citation IDs that were stripped


def _line_range_valid(source: Source, root: Path) -> bool:
    file_path = root / source.chunk.path
    if not file_path.is_file():
        return False
    try:
        line_count = sum(1 for _ in file_path.open("r", encoding="utf-8", errors="replace"))
    except OSError:
        return False
    start, end = source.chunk.start_line, source.chunk.end_line
    return 1 <= start <= end <= line_count


def validate_citations(text: str, packet: SourcePacket, root: Path) -> CitationResult:
    """Strip any ``[S#]`` citation that does not resolve to a valid source.

    A citation is valid when its ID exists in the packet, the referenced file
    exists under ``root``, and its line range fits within the file.
    """
    by_id = packet.by_id
    valid_ids: list[str] = []
    invalid_ids: list[str] = []
    seen_valid: set[str] = set()
    seen_invalid: set[str] = set()

    def replace(match: re.Match[str]) -> str:
        sid = f"S{match.group(1)}"
        source = by_id.get(sid)
        if source is not None and _line_range_valid(source, root):
            if sid not in seen_valid:
                seen_valid.add(sid)
                valid_ids.append(sid)
            return match.group(0)
        if sid not in seen_invalid:
            seen_invalid.add(sid)
            invalid_ids.append(sid)
        return ""  # strip invalid citation

    cleaned = _CITATION_RE.sub(replace, text)
    # Tidy up doubled spaces left by stripped citations.
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return CitationResult(text=cleaned, valid_ids=valid_ids, invalid_ids=invalid_ids)


def render_references(valid_ids: list[str], packet: SourcePacket) -> str:
    """Render a Markdown bullet list mapping cited IDs to ``path:Lx-Ly``."""
    by_id = packet.by_id
    if not valid_ids:
        return "_No validated source references._"
    lines = []
    for sid in valid_ids:
        src = by_id.get(sid)
        if src is not None:
            lines.append(f"- `[{sid}] {src.ref}`")
    return "\n".join(lines)
