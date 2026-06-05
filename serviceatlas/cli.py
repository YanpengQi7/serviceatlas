"""ServiceAtlas command-line interface.

ServiceAtlas analyses a service repository (code, configs, deployment manifests,
CI/CD) and produces source-grounded SRE knowledge: dependency maps, runbooks,
and — the flagship — PR reliability impact reports.
"""

from __future__ import annotations

import typer

from serviceatlas import __version__
from serviceatlas.config import load_config
from serviceatlas.store import MetadataStore

app = typer.Typer(
    add_completion=False,
    help="AI SRE knowledge compiler for production services.",
    no_args_is_help=True,
)


def _err(msg: str) -> None:
    typer.secho(msg, fg=typer.colors.RED, err=True)


def _ok(msg: str) -> None:
    typer.secho(msg, fg=typer.colors.GREEN)


def _require_db(config) -> None:
    if not config.db_path.exists():
        _err("ServiceAtlas is not initialised here. Run `serviceatlas init` first.")
        raise typer.Exit(code=1)


@app.command()
def version() -> None:
    """Print the ServiceAtlas version."""
    typer.echo(f"serviceatlas {__version__}")


@app.command()
def init(
    path: str = typer.Argument(".", help="Repository root to initialise."),
) -> None:
    """Create the .serviceatlas/ state dir and an empty database."""
    config = load_config(path)
    config.state_dir.mkdir(parents=True, exist_ok=True)
    config.docs_dir.mkdir(parents=True, exist_ok=True)
    store = MetadataStore(config.db_path)
    store.close()
    _ok(f"Initialised ServiceAtlas (state: {config.state_dir}, docs: {config.docs_dir})")


@app.command()
def scan(
    path: str = typer.Argument(".", help="Repository root to scan."),
) -> None:
    """Scan code, config, and deployment files into the metadata store."""
    from serviceatlas.ingest import ingest as run_ingest

    config = load_config(path)
    _require_db(config)
    with MetadataStore(config.db_path) as store:
        result = run_ingest(store, str(config.root))
    _ok(
        f"Scanned {result.files} files, {result.chunks} chunks, "
        f"{result.deps} dependency edges, {result.signals} reliability signals."
    )


@app.command()
def generate(
    path: str = typer.Argument(".", help="Repository root."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print what would be generated."),
    only: list[str] | None = typer.Option(
        None, "--only", help="Generate only these docs (by name)."
    ),
) -> None:
    """Generate the SRE documentation set from the scanned data."""
    from serviceatlas.llm.client import LLMError
    from serviceatlas.wiki.compiler import WikiCompiler

    config = load_config(path)
    _require_db(config)
    with MetadataStore(config.db_path) as store:
        if store.file_count() == 0:
            _err("Nothing scanned yet. Run `serviceatlas scan` first.")
            raise typer.Exit(code=1)
        try:
            compiler = WikiCompiler(config, store, dry_run=dry_run)
            results = compiler.build(only=only)
        except LLMError as exc:
            _err(str(exc))
            raise typer.Exit(code=1) from exc

    if dry_run:
        _ok("Dry run complete.")
        return
    for r in results:
        flag = "" if r.invalid_citations == 0 else f" ({r.invalid_citations} invalid citations stripped)"
        _ok(f"Wrote {r.filename} — {r.valid_citations} citations{flag}")


@app.command()
def ask(
    question: str = typer.Argument(..., help="Your question about the service."),
    path: str = typer.Option(".", "--path", help="Repository root."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Use the mock client."),
) -> None:
    """Answer an oncall/SRE question from the docs (with source fallback)."""
    from serviceatlas.ask.answerer import QuestionAnswerer
    from serviceatlas.llm.client import LLMError

    config = load_config(path)
    _require_db(config)
    with MetadataStore(config.db_path) as store:
        try:
            answerer = QuestionAnswerer(config, store, dry_run=dry_run)
            answer = answerer.answer(question)
        except LLMError as exc:
            _err(str(exc))
            raise typer.Exit(code=1) from exc

    typer.echo(answer.render())
    if answer.used_fallback:
        typer.secho(
            "\n(Note: doc evidence was thin; answer drew on raw source chunks.)",
            fg=typer.colors.YELLOW,
        )


@app.command()
def update(
    since: str = typer.Option("HEAD~1", "--since", help="Git ref to diff against."),
    path: str = typer.Option(".", "--path", help="Repository root."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Plan only; do not regenerate."),
) -> None:
    """Re-scan changed files and regenerate only affected docs."""
    from serviceatlas.ingest import ingest as run_ingest
    from serviceatlas.llm.client import LLMError
    from serviceatlas.update.gitdiff import GitDiffReader, GitError
    from serviceatlas.update.planner import UpdatePlanner
    from serviceatlas.wiki.compiler import WikiCompiler

    config = load_config(path)
    _require_db(config)

    try:
        diff = GitDiffReader(config.root).diff(since)
    except GitError as exc:
        _err(str(exc))
        raise typer.Exit(code=1) from exc

    if not diff.changed_files:
        _ok(f"No changes since {since}. Nothing to update.")
        return

    planner = UpdatePlanner(config.root)
    pages = sorted(planner.affected_pages(diff.changed_files))
    typer.echo(f"Changed files: {len(diff.changed_files)}")
    typer.echo(f"Affected docs: {', '.join(pages) if pages else '(none)'}")

    if dry_run or not pages:
        _ok("Dry run / nothing to regenerate.")
        return

    with MetadataStore(config.db_path) as store:
        run_ingest(store, str(config.root), only=diff.changed_files)
        try:
            compiler = WikiCompiler(config, store)
            results = compiler.build(only=pages)
        except LLMError as exc:
            _err(str(exc))
            raise typer.Exit(code=1) from exc

    for r in results:
        _ok(f"Updated {r.filename} — {r.valid_citations} citations")


@app.command()
def impact(
    since: str = typer.Option("HEAD~1", "--since", help="Git ref to diff against."),
    path: str = typer.Option(".", "--path", help="Repository root."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Use the mock client."),
) -> None:
    """Analyse a change set's reliability impact -> docs/service-atlas/pr-impact.md."""
    from serviceatlas.ingest import ingest as run_ingest
    from serviceatlas.llm.client import LLMError
    from serviceatlas.update.gitdiff import GitDiffReader, GitError
    from serviceatlas.update.impact import ImpactAnalyzer

    config = load_config(path)
    _require_db(config)

    try:
        diff = GitDiffReader(config.root).diff(since)
    except GitError as exc:
        _err(str(exc))
        raise typer.Exit(code=1) from exc

    if not diff.changed_files:
        _ok(f"No changes since {since}. No impact to analyse.")
        return

    with MetadataStore(config.db_path) as store:
        # Re-scan changed files so signals/deps reflect the working tree.
        run_ingest(store, str(config.root), only=diff.changed_files)
        try:
            analyzer = ImpactAnalyzer(config, store, dry_run=dry_run)
            report = analyzer.analyze(diff)
        except LLMError as exc:
            _err(str(exc))
            raise typer.Exit(code=1) from exc

    config.impact_path.parent.mkdir(parents=True, exist_ok=True)
    config.impact_path.write_text(report.render(), encoding="utf-8")
    _ok(f"Wrote reliability impact report to {config.impact_path}")
    typer.echo(f"  reliability-sensitive changes: {report.sensitive_count}")


if __name__ == "__main__":
    app()
