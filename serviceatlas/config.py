"""Configuration and path resolution for ServiceAtlas.

Settings come from environment variables with sensible defaults so the tool
works out of the box. The LLM layer reads ``OPENAI_API_KEY`` / ``SERVICEATLAS_MODEL``
and is off without a key or with ``SERVICEATLAS_LLM=off``.

Layout:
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

DEFAULT_MODEL = "gpt-4.1-mini"


@dataclass
class Config:
    """Resolved configuration for a single ServiceAtlas invocation."""

    root: Path
    model: str
    api_key: str | None
    base_url: str | None
    llm_off: bool
    temperature: float

    # --- derived paths -------------------------------------------------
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
    """Build a :class:`Config` from the environment and a repo root."""

    resolved_root = Path(root or ".").resolve()
    llm_off = os.environ.get("SERVICEATLAS_LLM", "").lower() == "off"

    return Config(
        root=resolved_root,
        model=os.environ.get("SERVICEATLAS_MODEL", DEFAULT_MODEL),
        api_key=os.environ.get("OPENAI_API_KEY"),
        base_url=os.environ.get("OPENAI_BASE_URL") or os.environ.get("SERVICEATLAS_BASE_URL"),
        llm_off=llm_off,
        temperature=float(os.environ.get("SERVICEATLAS_TEMPERATURE", "0.1")),
    )
