"""Shared pytest fixtures."""

from pathlib import Path

import pytest

from serviceatlas.config import Config


@pytest.fixture
def tmp_repo(tmp_path: Path) -> Path:
    """A tiny repo with a couple of source files."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text(
        "import redis\n"
        "from src.db import Database\n\n"
        "class App:\n"
        "    def run(self):\n"
        "        return 1\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "db.py").write_text(
        "import psycopg\n\n"
        "class Database:\n"
        "    def query(self):\n"
        "        return []\n",
        encoding="utf-8",
    )
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "junk.js").write_text("export const x = 1;\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def config(tmp_repo: Path) -> Config:
    return Config(
        root=tmp_repo,
        model="mock",
        api_key=None,
        base_url=None,
        use_mock=True,
        temperature=0.1,
    )
