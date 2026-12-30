"""scripts/action-comment.sh against a stand-in for the gh command."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "action-comment.sh"
GH = """#!/usr/bin/env bash
echo "$@" >> "$LOG"
if [ -n "${GH_FAILS:-}" ]; then exit 1; fi
if [[ "$*" == *--paginate* ]]; then printf '%s' "${EXISTING:-}"; exit 0; fi
for arg in "$@"; do case "$arg" in body=@*) cat "${arg#body=@}" >> "$LOG";; esac; done
"""


@pytest.fixture
def comment(tmp_path):
    gh = tmp_path / "gh"
    gh.write_text(GH)
    gh.chmod(0o755)
    report = tmp_path / "report.md"
    report.write_text("# Reliability settings changed\n")
    log = tmp_path / "log"

    def run(found=True, **env):
        log.write_text("")
        result = subprocess.run(
            ["bash", str(SCRIPT)], capture_output=True, text=True,
            env={"PATH": f"{tmp_path}:{os.environ['PATH']}", "LOG": str(log), "PR_NUMBER": "7",
                 "GITHUB_REPOSITORY": "o/r", "REPORT": str(report) if found else "", **env},
        )
        assert result.returncode == 0, result.stderr
        return log.read_text(), result.stdout

    return run


def test_first_report_is_posted(comment):
    log, _ = comment()
    assert "--method POST repos/o/r/issues/7/comments" in log
    assert "<!-- serviceatlas-impact -->\n# Reliability settings changed" in log


def test_second_report_replaces_the_first(comment):
    log, _ = comment(EXISTING="11\n12")
    assert "--method PATCH repos/o/r/issues/comments/11 " in log
    assert "POST" not in log


def test_nothing_found_means_no_comment(comment):
    log, _ = comment(found=False)
    assert "--method" not in log


def test_old_report_is_withdrawn_when_the_change_is_gone(comment):
    log, _ = comment(found=False, EXISTING="11")
    assert "--method PATCH" in log
    assert "no longer changes" in log


def test_read_only_token_does_not_fail_the_job(comment):
    _, out = comment(GH_FAILS="1")
    assert "::warning::" in out
