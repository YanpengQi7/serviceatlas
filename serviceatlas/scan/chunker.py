"""Split file content into line-numbered chunks for use as LLM evidence."""

from __future__ import annotations

from serviceatlas.store import Chunk

DEFAULT_CHUNK_LINES = 80
DEFAULT_OVERLAP = 10


class Chunker:
    """Slice file content into overlapping, line-numbered chunks.

    Line numbers are 1-based and inclusive, matching the citation format
    ``path:Lstart-Lend``.
    """

    def __init__(self, chunk_lines: int = DEFAULT_CHUNK_LINES, overlap: int = DEFAULT_OVERLAP):
        if chunk_lines <= 0:
            raise ValueError("chunk_lines must be positive")
        if overlap < 0 or overlap >= chunk_lines:
            raise ValueError("overlap must be in [0, chunk_lines)")
        self.chunk_lines = chunk_lines
        self.overlap = overlap

    def chunk(self, path: str, content: str) -> list[Chunk]:
        if not content:
            return []
        # Not splitlines(): it also splits on form feeds, which shifts line numbers.
        lines = content.removesuffix("\n").split("\n")

        chunks: list[Chunk] = []
        step = self.chunk_lines - self.overlap
        start = 0
        n = len(lines)
        while start < n:
            end = min(start + self.chunk_lines, n)
            body = "\n".join(lines[start:end])
            chunks.append(
                Chunk(
                    path=path,
                    start_line=start + 1,
                    end_line=end,
                    content=body,
                )
            )
            if end == n:
                break
            start += step
        return chunks
