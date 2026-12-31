from serviceatlas.ingest import ingest
from serviceatlas.scan.scanner import RepoScanner, is_supported
from serviceatlas.store import MetadataStore


def test_is_supported():
    assert is_supported("main.py")
    assert is_supported("Dockerfile")
    assert is_supported("api.tsx")
    assert not is_supported("image.png")


def test_scan_ignores_node_modules(tmp_repo):
    records = RepoScanner(tmp_repo).scan()
    paths = {r.path for r in records}
    assert "src/app.py" in paths
    assert "src/db.py" in paths
    assert not any("node_modules" in p for p in paths)


def test_scan_extracts_symbols(tmp_repo):
    records = {r.path: r for r in RepoScanner(tmp_repo).scan()}
    app = records["src/app.py"]
    assert "App" in app.classes
    assert any("redis" in imp for imp in app.imports)


def test_scan_ignores_own_output(tmp_repo):
    docs = tmp_repo / "docs" / "service-atlas"
    docs.mkdir(parents=True)
    (docs / "runbook.md").write_text("redis", encoding="utf-8")
    assert not any("service-atlas" in r.path for r in RepoScanner(tmp_repo).scan())


def test_a_scan_is_one_commit(tmp_repo):
    """A commit per file made a scan of a large repository take minutes."""
    with MetadataStore(tmp_repo / "x.db") as store:
        statements = []
        store.conn.set_trace_callback(statements.append)
        ingest(store, str(tmp_repo))
        rows = [i for i, s in enumerate(statements) if "INSERT" in s]
        commits = [i for i, s in enumerate(statements) if s == "COMMIT" and i > rows[0]]
        assert len(rows) > 3
        assert commits == [len(statements) - 1]
