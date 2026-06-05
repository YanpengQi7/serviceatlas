"""SQLite-backed metadata store for ServiceAtlas.

Holds four tables:

* ``files``   — one row per scanned file (path, language, size, preview, ...).
* ``chunks``  — line-numbered slices of files, used as LLM evidence.
* ``deps``    — dependency edges (imports + external systems like DB/cache/queue).
* ``signals`` — located reliability signals (retry/timeout/health-check/...).

The store is intentionally thin: plain ``sqlite3`` and small dataclasses, no ORM.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    path        TEXT UNIQUE NOT NULL,
    language    TEXT,
    size        INTEGER,
    line_count  INTEGER,
    preview     TEXT
);

CREATE TABLE IF NOT EXISTS chunks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    path        TEXT NOT NULL,
    start_line  INTEGER NOT NULL,
    end_line    INTEGER NOT NULL,
    content     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS deps (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    src_path    TEXT NOT NULL,
    target      TEXT NOT NULL,
    kind        TEXT NOT NULL,
    detail      TEXT
);

CREATE TABLE IF NOT EXISTS signals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    path        TEXT NOT NULL,
    kind        TEXT NOT NULL,
    detail      TEXT,
    start_line  INTEGER NOT NULL,
    end_line    INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chunks_path ON chunks(path);
CREATE INDEX IF NOT EXISTS idx_deps_src ON deps(src_path);
CREATE INDEX IF NOT EXISTS idx_signals_path ON signals(path);
"""


@dataclass
class FileRecord:
    """Metadata for a single scanned file."""

    path: str
    language: str
    size: int
    line_count: int
    preview: str
    # Extracted symbols (not persisted as columns; used during ingest).
    imports: list[str] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    functions: list[str] = field(default_factory=list)
    routes: list[str] = field(default_factory=list)


@dataclass
class Chunk:
    """A line-numbered slice of a file."""

    path: str
    start_line: int
    end_line: int
    content: str


@dataclass
class Dep:
    """A dependency edge from a source file to a target.

    ``kind`` is one of: ``import``, ``db``, ``cache``, ``queue``, ``http``.
    """

    src_path: str
    target: str
    kind: str
    detail: str = ""


@dataclass
class Signal:
    """A located reliability signal (retry/timeout/health-check/...)."""

    path: str
    kind: str
    detail: str
    start_line: int
    end_line: int

    @property
    def ref(self) -> str:
        return f"{self.path}:L{self.start_line}-L{self.end_line}"


class MetadataStore:
    """Wraps a SQLite database file holding ServiceAtlas's scan results."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # --- lifecycle -----------------------------------------------------
    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> MetadataStore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # --- writes --------------------------------------------------------
    def clear_paths(self, paths: list[str]) -> None:
        """Remove all rows associated with the given file paths (for re-ingest)."""
        if not paths:
            return
        marks = ",".join("?" for _ in paths)
        self.conn.execute(f"DELETE FROM files WHERE path IN ({marks})", paths)
        self.conn.execute(f"DELETE FROM chunks WHERE path IN ({marks})", paths)
        self.conn.execute(f"DELETE FROM deps WHERE src_path IN ({marks})", paths)
        self.conn.execute(f"DELETE FROM signals WHERE path IN ({marks})", paths)
        self.conn.commit()

    def clear_all(self) -> None:
        self.conn.executescript(
            "DELETE FROM files; DELETE FROM chunks; DELETE FROM deps; DELETE FROM signals;"
        )
        self.conn.commit()

    def upsert_file(self, rec: FileRecord) -> None:
        self.conn.execute(
            """
            INSERT INTO files (path, language, size, line_count, preview)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET
                language=excluded.language,
                size=excluded.size,
                line_count=excluded.line_count,
                preview=excluded.preview
            """,
            (rec.path, rec.language, rec.size, rec.line_count, rec.preview),
        )
        self.conn.commit()

    def add_chunks(self, chunks: list[Chunk]) -> None:
        self.conn.executemany(
            "INSERT INTO chunks (path, start_line, end_line, content) VALUES (?, ?, ?, ?)",
            [(c.path, c.start_line, c.end_line, c.content) for c in chunks],
        )
        self.conn.commit()

    def add_deps(self, deps: list[Dep]) -> None:
        self.conn.executemany(
            "INSERT INTO deps (src_path, target, kind, detail) VALUES (?, ?, ?, ?)",
            [(d.src_path, d.target, d.kind, d.detail) for d in deps],
        )
        self.conn.commit()

    def add_signals(self, signals: list[Signal]) -> None:
        self.conn.executemany(
            "INSERT INTO signals (path, kind, detail, start_line, end_line) "
            "VALUES (?, ?, ?, ?, ?)",
            [(s.path, s.kind, s.detail, s.start_line, s.end_line) for s in signals],
        )
        self.conn.commit()

    # --- reads ---------------------------------------------------------
    def get_files(self) -> list[FileRecord]:
        rows = self.conn.execute(
            "SELECT path, language, size, line_count, preview FROM files ORDER BY path"
        ).fetchall()
        return [
            FileRecord(
                path=r["path"],
                language=r["language"],
                size=r["size"],
                line_count=r["line_count"],
                preview=r["preview"],
            )
            for r in rows
        ]

    def get_chunks(self, path: str | None = None) -> list[Chunk]:
        if path is None:
            rows = self.conn.execute(
                "SELECT path, start_line, end_line, content FROM chunks ORDER BY path, start_line"
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT path, start_line, end_line, content FROM chunks "
                "WHERE path = ? ORDER BY start_line",
                (path,),
            ).fetchall()
        return [
            Chunk(r["path"], r["start_line"], r["end_line"], r["content"]) for r in rows
        ]

    def get_deps(self) -> list[Dep]:
        rows = self.conn.execute(
            "SELECT src_path, target, kind, detail FROM deps ORDER BY src_path"
        ).fetchall()
        return [Dep(r["src_path"], r["target"], r["kind"], r["detail"]) for r in rows]

    def get_signals(self, paths: list[str] | None = None) -> list[Signal]:
        if paths is None:
            rows = self.conn.execute(
                "SELECT path, kind, detail, start_line, end_line FROM signals "
                "ORDER BY path, start_line"
            ).fetchall()
        elif not paths:
            return []
        else:
            marks = ",".join("?" for _ in paths)
            rows = self.conn.execute(
                f"SELECT path, kind, detail, start_line, end_line FROM signals "
                f"WHERE path IN ({marks}) ORDER BY path, start_line",
                paths,
            ).fetchall()
        return [
            Signal(r["path"], r["kind"], r["detail"], r["start_line"], r["end_line"])
            for r in rows
        ]

    def file_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]

    def signal_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0]

    def chunk_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
