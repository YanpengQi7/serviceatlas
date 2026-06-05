"""Ingestion orchestration: scan -> chunk -> persist (files, chunks, deps, signals)."""

from __future__ import annotations

from dataclasses import dataclass

from serviceatlas.scan.chunker import Chunker
from serviceatlas.scan.reliability import Signal, extract_signals
from serviceatlas.scan.scanner import RepoScanner
from serviceatlas.store import Chunk, Dep, FileRecord, MetadataStore


@dataclass
class IngestResult:
    files: int
    chunks: int
    deps: int
    signals: int


def _import_deps(rec: FileRecord) -> list[Dep]:
    """Turn a file's imports into ``import`` dependency edges."""
    return [Dep(src_path=rec.path, target=imp, kind="import") for imp in rec.imports]


def _record_to_rows(
    rec: FileRecord, scanner: RepoScanner, chunker: Chunker
) -> tuple[list[Chunk], list[Dep], list[Signal]]:
    """Read the file's full content to build chunks, deps, and reliability signals."""
    from serviceatlas.scan.extract import extract  # local import to avoid cycle

    abs_path = scanner.root / rec.path
    content = abs_path.read_text(encoding="utf-8", errors="replace")
    chunks = chunker.chunk(rec.path, content)

    deps = _import_deps(rec)
    ex = extract(content, rec.language)
    for kind, target in ex.systems:
        deps.append(Dep(src_path=rec.path, target=target, kind=kind))

    signals = extract_signals(content, rec.language, rec.path)
    return chunks, deps, signals


def ingest(
    store: MetadataStore,
    root: str,
    only: list[str] | None = None,
) -> IngestResult:
    """Scan ``root`` (or only the given relative paths) and persist results.

    When ``only`` is provided, just those paths are re-ingested (their previous
    rows are cleared first) — used by incremental updates.
    """
    scanner = RepoScanner(root)
    chunker = Chunker()

    if only is not None:
        store.clear_paths(only)
        records = scanner.scan_paths(only)
    else:
        store.clear_all()
        records = scanner.scan()

    total_chunks = 0
    total_deps = 0
    total_signals = 0
    for rec in records:
        store.upsert_file(rec)
        chunks, deps, signals = _record_to_rows(rec, scanner, chunker)
        if chunks:
            store.add_chunks(chunks)
            total_chunks += len(chunks)
        if deps:
            store.add_deps(deps)
            total_deps += len(deps)
        if signals:
            store.add_signals(signals)
            total_signals += len(signals)

    return IngestResult(
        files=len(records),
        chunks=total_chunks,
        deps=total_deps,
        signals=total_signals,
    )
