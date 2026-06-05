from serviceatlas.scan.scanner import RepoScanner, is_supported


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


def test_scan_paths_subset(tmp_repo):
    records = RepoScanner(tmp_repo).scan_paths(["src/db.py", "missing.py"])
    assert len(records) == 1
    assert records[0].path == "src/db.py"
