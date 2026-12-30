"""The committed sample output must be what the tool really writes.

After an intended change: UPDATE_SAMPLES=1 pytest tests/test_sample_output.py
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from serviceatlas.cli import app

EXAMPLES = Path(__file__).parent.parent / "examples"
SAMPLES = EXAMPLES / "sample-service" / "sample-output"


def _run(*args):
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output


def _compare(name, text):
    if os.environ.get("UPDATE_SAMPLES"):
        (SAMPLES / name).write_text(text, encoding="utf-8")
    assert (SAMPLES / name).read_text(encoding="utf-8") == text


def test_samples(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    root = tmp_path / "service"
    shutil.copytree(EXAMPLES / "sample-service", root)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    for args in (["init"], ["add", "-A"], ["commit", "-m", "base"]):
        subprocess.run([*git, *args], cwd=root, check=True, capture_output=True)

    _run("generate", str(root))
    for name in ("dependencies.md", "observability.md"):
        _compare(name, (root / "docs/service-atlas" / name).read_text(encoding="utf-8"))

    subprocess.run([sys.executable, str(EXAMPLES / "make_change.py"), str(root)], check=True)
    _run("impact", "--since", "HEAD", "--path", str(root))
    _compare("pr-impact.md", (root / ".serviceatlas/pr-impact.md").read_text(encoding="utf-8"))
