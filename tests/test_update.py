import subprocess

import pytest

from serviceatlas.update.gitdiff import GitDiffReader, GitError
from serviceatlas.update.planner import UpdatePlanner


def _git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True)


@pytest.fixture
def git_repo(tmp_path):
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "main.py").write_text("import redis\nx = 1\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-m", "init")
    # second commit modifies a file
    (tmp_path / "main.py").write_text("import redis\nx = 2\n", encoding="utf-8")
    (tmp_path / "Dockerfile").write_text("FROM python:3.11\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-m", "change")
    return tmp_path


def test_gitdiff_changed_files(git_repo):
    diff = GitDiffReader(git_repo).diff("HEAD~1")
    assert "main.py" in diff.changed_files
    assert "Dockerfile" in diff.changed_files


def test_gitdiff_errors_without_git(tmp_path):
    with pytest.raises(GitError):
        GitDiffReader(tmp_path).diff("HEAD~1")


def test_planner_maps_pages(git_repo):
    planner = UpdatePlanner(git_repo)
    pages = planner.affected_pages(["main.py", "Dockerfile"])
    # Dockerfile -> dependencies/runbook; main.py (entrypoint + redis) -> overview/deps
    assert "dependencies" in pages
    assert "service-overview" in pages
    assert "runbook" in pages


def test_planner_config_only():
    planner = UpdatePlanner(".")
    pages = planner.affected_pages(["k8s/values.yaml"])
    assert "dependencies" in pages
    assert "runbook" in pages
