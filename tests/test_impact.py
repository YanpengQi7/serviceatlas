from serviceatlas.ingest import ingest
from serviceatlas.store import MetadataStore
from serviceatlas.update.gitdiff import DiffResult
from serviceatlas.update.impact import ImpactAnalyzer


def test_impact_report_renders(config):
    store = MetadataStore(config.db_path)
    ingest(store, str(config.root))
    analyzer = ImpactAnalyzer(config, store, dry_run=True)
    diff = DiffResult(
        changed_files=["src/app.py"],
        summary="src/app.py | 2 +-",
        hunks={"src/app.py": [(1, 5)]},
    )
    report = analyzer.analyze(diff)
    store.close()

    out = report.render()
    assert "# PR Reliability Impact Report" in out
    assert "## Changed Reliability-Sensitive Areas" in out
    assert "## Blast Radius" in out
    assert "## Changed Files" in out
    assert "src/app.py" in out
    assert "SERVICEATLAS:START" in out


def test_sensitive_signals_filtered_by_hunks(config):
    store = MetadataStore(config.db_path)
    ingest(store, str(config.root))
    analyzer = ImpactAnalyzer(config, store, dry_run=True)

    # src/app.py imports redis (a critical/external signal). Limit hunks to a
    # line range that excludes the import -> no sensitive signals matched there.
    diff = DiffResult(
        changed_files=["src/app.py"],
        summary="x",
        hunks={"src/app.py": [(999, 1000)]},
    )
    report = analyzer.analyze(diff)
    store.close()
    assert report.sensitive_count == 0


def test_blast_radius_uses_graph(config):
    store = MetadataStore(config.db_path)
    ingest(store, str(config.root))
    analyzer = ImpactAnalyzer(config, store, dry_run=True)
    # src/db.py is imported by src/app.py -> app should appear as a dependent.
    diff = DiffResult(changed_files=["src/db.py"], summary="x", hunks={"src/db.py": [(1, 10)]})
    report = analyzer.analyze(diff)
    store.close()
    assert "src/app.py" in report.blast_radius.get("src/db.py", [])
