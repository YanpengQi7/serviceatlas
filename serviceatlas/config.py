"""Configuration and path resolution for ServiceAtlas.

Settings come from environment variables with sensible defaults so the tool
works out of the box. The LLM layer reads ``OPENAI_API_KEY`` / ``SERVICEATLAS_MODEL``
and supports a deterministic offline mode via ``SERVICEATLAS_LLM=mock``.

Layout:
* ``.serviceatlas/``     — internal state (the SQLite database).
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
    use_mock: bool
    temperature: float

    # --- derived paths -------------------------------------------------
    @property
    def state_dir(self) -> Path:
        return self.root / STATE_DIR

    @property
    def db_path(self) -> Path:
        return self.state_dir / DB_NAME

    @property
    def docs_dir(self) -> Path:
        return self.root / DOCS_DIR

    @property
    def impact_path(self) -> Path:
        return self.docs_dir / IMPACT_FILE


def load_config(root: str | os.PathLike[str] | None = None) -> Config:
    """Build a :class:`Config` from the environment and a repo root."""

    resolved_root = Path(root or ".").resolve()
    env_mock = os.environ.get("SERVICEATLAS_LLM", "").lower() == "mock"

    return Config(
        root=resolved_root,
        model=os.environ.get("SERVICEATLAS_MODEL", DEFAULT_MODEL),
        api_key=os.environ.get("OPENAI_API_KEY"),
        base_url=os.environ.get("OPENAI_BASE_URL") or os.environ.get("SERVICEATLAS_BASE_URL"),
        use_mock=env_mock,
        temperature=float(os.environ.get("SERVICEATLAS_TEMPERATURE", "0.1")),
    )
