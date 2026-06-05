"""Recursively scan a repository into :class:`FileRecord` objects."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from serviceatlas.scan.extract import detect_language, extract
from serviceatlas.store import FileRecord

IGNORE_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    "target",
    ".venv",
    "venv",
    "__pycache__",
    ".idea",
    ".vscode",
    ".serviceatlas",
}

SUPPORTED_EXTS = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".java",
    ".go",
    ".md",
    ".yml",
    ".yaml",
    ".json",
    ".toml",
    ".tf",
    ".tfvars",
}

PREVIEW_LINES = 200
MAX_BYTES = 1_000_000  # skip files larger than ~1MB (likely generated/binary)


def is_supported(filename: str) -> bool:
    if filename == "Dockerfile" or filename.startswith("Dockerfile"):
        return True
    return any(filename.endswith(ext) for ext in SUPPORTED_EXTS)


class RepoScanner:
    """Walk a repo root, yielding metadata + extracted symbols per file."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def iter_paths(self) -> Iterator[Path]:
        """Yield absolute paths of supported, non-ignored files."""
        stack = [self.root]
        while stack:
            current = stack.pop()
            try:
                entries = sorted(current.iterdir())
            except (PermissionError, NotADirectoryError):
                continue
            for entry in entries:
                if entry.is_symlink():
                    continue
                if entry.is_dir():
                    if entry.name not in IGNORE_DIRS:
                        stack.append(entry)
                elif entry.is_file() and is_supported(entry.name):
                    yield entry

    def scan(self) -> list[FileRecord]:
        records: list[FileRecord] = []
        for path in self.iter_paths():
            rec = self._read_file(path)
            if rec is not None:
                records.append(rec)
        return records

    def scan_paths(self, rel_paths: list[str]) -> list[FileRecord]:
        """Scan only the given repo-relative paths (used by incremental update)."""
        records: list[FileRecord] = []
        for rel in rel_paths:
            abs_path = self.root / rel
            if abs_path.is_file() and is_supported(abs_path.name):
                rec = self._read_file(abs_path)
                if rec is not None:
                    records.append(rec)
        return records

    def _read_file(self, path: Path) -> FileRecord | None:
        try:
            if path.stat().st_size > MAX_BYTES:
                return None
            content = path.read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            return None

        rel = path.relative_to(self.root).as_posix()
        language = detect_language(path.name)
        lines = content.splitlines()
        preview = "\n".join(lines[:PREVIEW_LINES])
        ex = extract(content, language)

        return FileRecord(
            path=rel,
            language=language,
            size=len(content.encode("utf-8")),
            line_count=len(lines),
            preview=preview,
            imports=ex.imports,
            classes=ex.classes,
            functions=ex.functions,
            routes=ex.routes,
        )
