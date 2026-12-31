"""scripts/action-comment.sh against a stand-in for the gh command."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "action-comment.sh"
GH = """#!/usr/bin/env bash
echo "$@" >> "$LOG"
if [ -n "${GH_FAILS:-}" ]; then exit 1; fi
if [[ "$*" == *--paginate* ]] && [ -n "${COMMENTS:-}" ]; then jq -r "${@: -1}" <<< "$COMMENTS"; exit 0; fi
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


def test_each_directory_has_its_own_comment(comment):
    log, _ = comment(INPUT_PATH="services/pay")
    assert "<!-- serviceatlas-impact: services/pay -->\nDirectory: `services/pay`\n\n# Reliability" in log
    log, _ = comment(INPUT_PATH=".")
    assert "<!-- serviceatlas-impact -->\n# Reliability" in log


@pytest.mark.skipif(not shutil.which("jq"), reason="needs jq")
def test_only_the_comment_of_this_directory_is_replaced(comment):
    bot = {"user": {"type": "Bot"}, "author_association": "NONE"}
    pages = json.dumps([
        {"id": 1, "body": "about <!-- serviceatlas-impact -->", **bot},
        {"id": 2, "body": "<!-- serviceatlas-impact -->\nreport", **bot},
        {"id": 3, "body": "<!-- serviceatlas-impact: services/pay -->\nreport", **bot},
    ])
    for path, number in ((".", 2), ("services/pay", 3)):
        log, _ = comment(INPUT_PATH=path, COMMENTS=pages)
        assert f"--method PATCH repos/o/r/issues/comments/{number} " in log
    log, _ = comment(INPUT_PATH="services/other", COMMENTS=pages)
    assert "--method POST" in log


@pytest.mark.skipif(not shutil.which("jq"), reason="needs jq")
def test_comment_of_an_outsider_is_not_taken_over(comment):
    def written_by(number, kind, association):
        return {"id": number, "body": "<!-- serviceatlas-impact -->\nreport",
                "user": {"type": kind}, "author_association": association}

    outsider = written_by(1, "User", "NONE")
    log, _ = comment(COMMENTS=json.dumps([outsider]))
    assert "--method POST" in log and "PATCH" not in log
    log, _ = comment(found=False, COMMENTS=json.dumps([outsider]))
    assert "--method" not in log
    # The token can also belong to a person who works on the repository.
    for own in (written_by(2, "Bot", "NONE"), written_by(2, "User", "MEMBER")):
        log, _ = comment(COMMENTS=json.dumps([outsider, own]))
        assert "--method PATCH repos/o/r/issues/comments/2 " in log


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
    assert "no changed reliability setting left" in log


def test_read_only_token_does_not_fail_the_job(comment):
    _, out = comment(GH_FAILS="1")
    assert "::warning::" in out
