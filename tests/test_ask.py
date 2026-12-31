from typer.testing import CliRunner

from serviceatlas.cli import app


def _ask(repo, question):
    result = CliRunner().invoke(app, ["ask", question, "--path", str(repo)])
    assert result.exit_code == 0, result.output
    return result.output


def test_the_matching_places_are_listed(tmp_repo):
    assert _ask(tmp_repo, "Database class query").splitlines()[0] == "- `src/db.py:L1-L5`"


def test_no_match(tmp_repo):
    assert _ask(tmp_repo, "zebra") == "No match.\n"
