"""Where ServiceAtlas keeps its files.

* ``.serviceatlas/``      — the SQLite database and the pull request report.
* ``docs/service-atlas/`` — generated, human-readable Markdown docs.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Internal state directory (not meant to be read by humans).
STATE_DIR = ".serviceatlas"
DB_NAME = "serviceatlas.db"

# Where generated docs live (committed/reviewed like any other docs).
DOCS_DIR = "docs/service-atlas"
IMPACT_FILE = "pr-impact.md"


@dataclass
class Config:
    """The paths of a single ServiceAtlas invocation."""

    root: Path

    @property
    def state_dir(self) -> Path:
        return self.root / STATE_DIR

    def create_state_dir(self) -> None:
        """Create ``.serviceatlas/`` and keep it out of the user's git status."""
        self.state_dir.mkdir(parents=True, exist_ok=True)
        ignore = self.state_dir / ".gitignore"
        if not ignore.exists():
            ignore.write_text("*\n", encoding="utf-8")

    @property
    def db_path(self) -> Path:
        return self.state_dir / DB_NAME

    @property
    def docs_dir(self) -> Path:
        return self.root / DOCS_DIR

    @property
    def impact_path(self) -> Path:
        return self.state_dir / IMPACT_FILE


def load_config(root: str | os.PathLike[str] | None = None) -> Config:
    return Config(root=Path(root or ".").resolve())
