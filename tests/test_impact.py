import subprocess
import sys

import pytest
from typer.testing import CliRunner

from serviceatlas.cli import app

PAY = '''import requests


def a():
    return requests.get("http://a", timeout=30)


def b():
    return requests.get("http://b", timeout=5)
'''


def _git(root, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=root, check=True, capture_output=True,
    )


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    service = tmp_path / "svc" / "app"
    service.mkdir(parents=True)
    (service / "pay.py").write_text(PAY)
    (service / "main.py").write_text("from .pay import a\n")
    _git(tmp_path, "init", "-b", "main")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-m", "base")
    _git(tmp_path, "checkout", "-b", "pr")
    text = PAY.replace("timeout=30", "timeout=1").replace(', timeout=5', "")
    (service / "pay.py").write_text(text)
    return tmp_path


def _impact(path, since="main", options=("--include-code",)):
    result = CliRunner().invoke(app, ["impact", "--since", since, "--path", str(path), *options])
    return result, path / ".serviceatlas" / "pr-impact.md"


def test_report(repo):
    result, report = _impact(repo)
    assert result.exit_code == 0, result.output
    text = report.read_text()
    assert "| changed | Timeout: `timeout` | `30` | `1` | `svc/app/pay.py:5` |" in text
    assert "| removed | Timeout: `timeout` | `5` | — | `svc/app/pay.py:9` (old file) |" in text
    assert "- `svc/app/pay.py`: `svc/app/main.py`" in text


def test_subdirectory_of_a_git_repository(repo):
    _, report = _impact(repo / "svc")
    assert "`app/pay.py:5`" in report.read_text()


def test_commits_on_main_after_the_branch_point_are_not_reported(repo):
    _git(repo, "commit", "-am", "pr")
    _git(repo, "checkout", "main")
    (repo / "other.py").write_text("timeout = 99\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "someone else")
    _git(repo, "checkout", "pr")
    _, report = _impact(repo)
    assert "other.py" not in report.read_text()


def test_deleted_file_with_importers(repo):
    (repo / "svc" / "app" / "pay.py").unlink()
    _, report = _impact(repo)
    text = report.read_text()
    assert text.count("| removed |") == 2
    assert "- `svc/app/pay.py`: `svc/app/main.py`" in text


def test_nothing_found_leaves_no_report(repo):
    _impact(repo)
    (repo / "svc" / "app" / "pay.py").write_text(PAY + "\n\nx = 1\n")
    result, report = _impact(repo)
    assert result.exit_code == 0
    assert "found" in result.output
    assert not report.exists()


def test_unknown_ref(repo):
    result, _ = _impact(repo, since="nope")
    assert result.exit_code == 1
    assert "Traceback" not in result.output


def test_state_stays_out_of_git_status(repo):
    _impact(repo)
    out = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True)
    assert ".serviceatlas" not in out.stdout


def test_table_cells_are_escaped(repo):
    (repo / "x.py").write_text("timeout = `5` | '@someone'\n")
    _git(repo, "add", "-A")
    _, report = _impact(repo)
    assert "`'5' \\| '@someone'`" in report.read_text()


def test_long_values_show_the_part_that_differs(repo):
    line = 'timeout = config.duration_with_default("http_config.read_timeout", config.http.read_timeout, {})\n'
    (repo / "x.py").write_text(line.format(30))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "x")
    (repo / "x.py").write_text(line.format(600))
    _, report = _impact(repo, since="HEAD")
    assert "read_timeout, 30)` |" in report.read_text()
    assert "read_timeout, 600)` |" in report.read_text()


def test_repository_is_not_read_when_no_setting_changed(repo, monkeypatch):
    (repo / "svc" / "app" / "pay.py").write_text(PAY + "\n\nx = 1\n")
    monkeypatch.setattr("serviceatlas.ingest.ingest", lambda *a: pytest.fail("scanned"))
    result, _ = _impact(repo)
    assert result.exit_code == 0, result.output
    assert "No changed timeout" in result.output


def test_long_text_does_not_hide_the_number(repo):
    (repo / "x.py").write_text(
        'READ_TIMEOUT = Field(description="Seconds to wait for one read from the socket, not the whole body", default=10)\n')
    _git(repo, "add", "-A")
    _, report = _impact(repo)
    assert '`Field(description="…", default=10)`' in report.read_text()


def test_kubernetes_variable_in_a_real_diff(repo):
    text = 'env:\n  - name: HTTP_TIMEOUT\n    value: "30"\n  - name: X\n    value: "1"\n'
    (repo / "d.yaml").write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "x")
    (repo / "d.yaml").write_text(text.replace("30", "5"))
    _, report = _impact(repo, since="HEAD")
    assert """| changed | Timeout: `HTTP_TIMEOUT` | `"30"` | `"5"` | `d.yaml:3` |""" in report.read_text()


def test_python_dash_m():
    out = subprocess.run([sys.executable, "-m", "serviceatlas", "version"], capture_output=True, text=True)
    assert out.stdout.startswith("serviceatlas "), out.stderr


NOT_SHOWN = "Not shown: 2 changed settings outside configuration files, such as in program code."


def test_only_configuration_files_by_default(repo):
    (repo / "values.yaml").write_text("replicas: 3\n")
    _git(repo, "add", "-A")
    result, report = _impact(repo, options=())
    assert result.exit_code == 0, result.output
    text = report.read_text()
    assert "| added | Capacity: `replicas` | — | `3` | `values.yaml:1` |" in text
    assert "pay.py" not in text
    assert f"{NOT_SHOWN} To see them, use `--include-code`, or `include-code: true`" in text


def test_only_code_changed(repo):
    _impact(repo)
    result, report = _impact(repo, options=())
    assert result.exit_code == 0
    assert "setting found in configuration files." in result.output
    assert NOT_SHOWN in result.output
    assert not report.exists()


def test_nothing_is_left_out_with_the_option(repo):
    result, _ = _impact(repo)
    assert "Not shown" not in result.output
