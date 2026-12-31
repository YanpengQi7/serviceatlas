"""scripts/action-run.sh in a clone whose remote is out of reach."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


def _git(root, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=root, check=True, capture_output=True,
    )


@pytest.fixture
def run(tmp_path):
    """Run the script. The venv it makes gets a stand-in for the package, so
    nothing is downloaded; the stand-in prints its arguments."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    (repo / "logging.py").write_text("raise SystemExit('code from the checkout ran')\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "base")
    _git(repo, "remote", "add", "origin", str(tmp_path / "gone"))

    python = tmp_path / "python"
    python.write_text(
        f'#!/usr/bin/env bash\nset -e\n"{sys.executable}" "${{@:1:$#-1}}" --without-pip "${{@: -1}}"\n'
        'printf "#!/bin/sh\\n" > "${@: -1}/bin/pip"\n'
        'printf "#!/bin/sh\\necho \\"\\$@\\"\\n" > "${@: -1}/bin/serviceatlas"\n'
        'chmod +x "${@: -1}/bin/pip" "${@: -1}/bin/serviceatlas"\n'
    )
    python.chmod(0o755)

    def run(**env):
        return subprocess.run(
            ["bash", str(ROOT / "scripts" / "action-run.sh")], cwd=repo, capture_output=True, text=True,
            env={"PATH": os.environ["PATH"], "PYTHON": str(python), "RUNNER_TEMP": str(tmp_path),
                 "GITHUB_ACTION_PATH": str(ROOT), "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
                 "GITHUB_OUTPUT": str(tmp_path / "output"), "INPUT_PATH": ".", "INPUT_BASE_REF": "",
                 "BASE_BRANCH": "main", **env},
        )

    run.repo = repo
    return run


def test_modules_in_the_checkout_are_not_imported(run):
    _git(run.repo, "update-ref", "refs/remotes/origin/main", "main")
    result = run()
    assert "code from the checkout ran" not in result.stderr
    assert result.returncode == 0, result.stderr


def test_a_base_branch_that_is_there_is_not_fetched(run):
    _git(run.repo, "update-ref", "refs/remotes/origin/main", "main")
    result = run()
    assert "impact --since origin/main" in result.stdout, result.stderr


def test_a_base_branch_that_is_missing_is_fetched(run):
    result = run()
    assert result.returncode != 0
    assert "gone" in result.stderr


@pytest.mark.parametrize(("value", "expected"), [("true", True), ("false", False), ("", False)])
def test_include_code(run, value, expected):
    _git(run.repo, "update-ref", "refs/remotes/origin/main", "main")
    result = run(INPUT_INCLUDE_CODE=value)
    assert result.returncode == 0, result.stderr
    assert ("--include-code" in result.stdout) is expected
