"""ServiceAtlas command line.

``impact`` is the main command: it lists the reliability settings that a change
set touches. ``generate`` and ``ask`` describe a service.
"""

from __future__ import annotations

import typer

from serviceatlas import __version__
from serviceatlas.config import load_config
from serviceatlas.store import MetadataStore

app = typer.Typer(
    add_completion=False,
    help="See which timeouts, retries and other reliability settings a change touches.",
    no_args_is_help=True,
)


def _err(msg: str) -> None:
    typer.secho(msg, fg=typer.colors.RED, err=True)


def _ok(msg: str) -> None:
    typer.secho(msg, fg=typer.colors.GREEN)


def _root(path: str):
    config = load_config(path)
    if not config.root.is_dir():
        _err(f"Not a directory: {config.root}")
        raise typer.Exit(code=1)
    config.create_state_dir()
    return config


def _rescan(store: MetadataStore, config):
    """Scan everything again. It takes seconds and avoids answers from old data."""
    from serviceatlas.ingest import ingest

    result = ingest(store, str(config.root))
    if result.files == 0:
        _err(f"No supported files found in {config.root}")
        raise typer.Exit(code=1)
    return result


@app.command()
def version() -> None:
    """Print the ServiceAtlas version."""
    typer.echo(f"serviceatlas {__version__}")


@app.command()
def generate(
    path: str = typer.Argument(".", help="Directory of the service."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print what would be generated."),
    only: list[str] | None = typer.Option(None, "--only", help="Generate only this doc (repeatable)."),
    since: str | None = typer.Option(
        None, "--since", help="Regenerate only docs affected by changes since this git ref."
    ),
) -> None:
    """Write docs about the service to docs/service-atlas/."""
    from serviceatlas.llm.client import LLMError
    from serviceatlas.llm.prompts import PAGE_SPEC_BY_NAME
    from serviceatlas.update.gitdiff import GitDiffReader, GitError
    from serviceatlas.update.planner import UpdatePlanner
    from serviceatlas.wiki.compiler import DocExistsError, WikiCompiler

    unknown = sorted(set(only or []) - set(PAGE_SPEC_BY_NAME))
    if unknown:
        _err(f"Unknown doc: {', '.join(unknown)}. Choose from: {', '.join(PAGE_SPEC_BY_NAME)}")
        raise typer.Exit(code=1)

    config = _root(path)
    try:
        if since:
            changed = GitDiffReader(config.root).diff(since).changed_files
            affected = UpdatePlanner(config.root).affected_pages(changed)
            only = sorted(affected & set(only)) if only else sorted(affected)
            if not only:
                _ok(f"No doc is affected by the changes since {since}.")
                return
        with MetadataStore(config.db_path) as store:
            _rescan(store, config)
            compiler = WikiCompiler(config, store, dry_run=dry_run)
            results = compiler.build(only=only)
    except (GitError, LLMError, DocExistsError) as exc:
        _err(str(exc))
        raise typer.Exit(code=1) from exc

    if dry_run:
        return
    for r in results:
        note = ""
        if compiler.client is not None:
            note = f" ({r.valid_citations} citations"
            note += f", {r.invalid_citations} invalid ones removed)" if r.invalid_citations else ")"
        _ok(f"Wrote {r.path}{note}")
    skipped = [n for n in only or PAGE_SPEC_BY_NAME if n not in {r.name for r in results}]
    if skipped:
        typer.echo(f"Skipped, needs a model (set OPENAI_API_KEY): {', '.join(skipped)}")


@app.command()
def ask(
    question: str = typer.Argument(..., help="Your question about the service."),
    path: str = typer.Option(".", "--path", help="Directory of the service."),
) -> None:
    """Answer a question. Without a model: list the places that match it."""
    from serviceatlas.ask.answerer import QuestionAnswerer
    from serviceatlas.llm.client import LLMError

    config = _root(path)
    try:
        with MetadataStore(config.db_path) as store:
            _rescan(store, config)
            answer = QuestionAnswerer(config, store).answer(question)
    except LLMError as exc:
        _err(str(exc))
        raise typer.Exit(code=1) from exc
    typer.echo(answer.render())


@app.command()
def impact(
    since: str = typer.Option("HEAD~1", "--since", help="Git ref to compare with, e.g. main."),
    path: str = typer.Option(".", "--path", help="Directory of the service."),
    no_model: bool = typer.Option(False, "--no-model", help="Never call a model."),
    include_code: bool = typer.Option(
        False, "--include-code",
        help="Also list settings outside configuration files, such as in program code."),
) -> None:
    """List the reliability settings changed in configuration files since a git ref.

    The exit code is 0 with and without changes, and 1 if the comparison failed.
    The report is saved only if it lists a setting.
    """
    from serviceatlas.llm.client import LLMError
    from serviceatlas.update.gitdiff import GitDiffReader, GitError
    from serviceatlas.update.impact import (
        ImpactAnalyzer,
        ReliabilityImpactReport,
        reported_settings,
    )

    config = _root(path)
    config.impact_path.unlink(missing_ok=True)  # never leave an old report behind
    try:
        diff = GitDiffReader(config.root).diff(since)
        if not diff.changed_files:
            _ok(f"No changes since {since}.")
            return
        changes, left_out = reported_settings(diff, include_code)
        if not changes:
            # Most changes end here. Reading the repository is only needed to
            # find the files that import a changed one.
            typer.echo(ReliabilityImpactReport(
                diff.changed_files, left_out=left_out, include_code=include_code).render())
            return
        with MetadataStore(config.db_path) as store:
            _rescan(store, config)
            report = ImpactAnalyzer(config, store, use_model=not no_model,
                                    include_code=include_code).analyze(diff)
    except (GitError, LLMError) as exc:
        _err(str(exc))
        raise typer.Exit(code=1) from exc

    text = report.render()
    typer.echo(text)
    config.impact_path.write_text(text, encoding="utf-8")
    typer.echo(f"Saved to {config.impact_path}", err=True)


if __name__ == "__main__":
    app()
