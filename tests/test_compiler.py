from serviceatlas.ingest import ingest
from serviceatlas.store import MetadataStore
from serviceatlas.wiki import markers
from serviceatlas.wiki.compiler import WikiCompiler


class FakeClient:
    """Cites the first source ID it sees, like the real mock but terser."""

    def complete(self, system, user):  # noqa: ANN001
        import re

        ids = re.findall(r"\[S\d+\]", user)
        cite = ids[0] if ids else ""
        return f"## Summary\nGenerated body {cite}\n\n## Key Findings\n- one\n\n## Open Questions\n- none"


def _setup(config):
    store = MetadataStore(config.db_path)
    ingest(store, str(config.root))
    return store


def test_build_writes_all_pages(config):
    store = _setup(config)
    compiler = WikiCompiler(config, store, client=FakeClient())
    results = compiler.build()
    store.close()

    assert len(results) == 3
    for r in results:
        assert r.path.exists()
        text = r.path.read_text()
        assert markers.START in text and markers.END in text
        assert "## Related Pages" in text
        assert "## Source References" in text


def test_dry_run_writes_nothing(config):
    store = _setup(config)
    compiler = WikiCompiler(config, store, dry_run=True)
    results = compiler.build()
    store.close()
    assert all(not r.written for r in results)
    assert not any(r.path.exists() for r in results)


def test_update_preserves_human_edits(config):
    store = _setup(config)
    compiler = WikiCompiler(config, store, client=FakeClient())
    compiler.build(only=["service-overview"])

    arch = config.docs_dir / "service-overview.md"
    text = arch.read_text()
    text += "\n## My Manual Notes\nKeep me.\n"
    arch.write_text(text)

    # Rebuild only that doc; manual notes outside markers must survive.
    compiler.build(only=["service-overview"])
    store.close()
    updated = arch.read_text()
    assert "Keep me." in updated
