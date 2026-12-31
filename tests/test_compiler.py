import pytest

from serviceatlas.ingest import ingest
from serviceatlas.store import MetadataStore
from serviceatlas.wiki.compiler import DocExistsError, WikiCompiler


@pytest.fixture
def store(config):
    with MetadataStore(config.db_path) as store:
        ingest(store, str(config.root))
        yield store


def test_pages_are_written(config, store):
    results = WikiCompiler(config, store).build()
    assert [r.name for r in results] == ["dependencies", "observability"]
    assert "Redis" in results[0].path.read_text()


def test_dry_run_writes_nothing(config, store):
    results = WikiCompiler(config, store, dry_run=True).build()
    assert not any(r.path.exists() for r in results)


def test_text_outside_the_markers_is_kept(config, store):
    compiler = WikiCompiler(config, store)
    compiler.build(only=["dependencies"])
    page = config.docs_dir / "dependencies.md"
    page.write_text(page.read_text() + "\n## My notes\nKeep me.\n")
    compiler.build(only=["dependencies"])
    assert "Keep me." in page.read_text()


def test_a_page_without_markers_is_not_overwritten(config, store):
    config.docs_dir.mkdir(parents=True)
    page = config.docs_dir / "dependencies.md"
    page.write_text("mine")
    with pytest.raises(DocExistsError):
        WikiCompiler(config, store).build()
    assert page.read_text() == "mine"
