from serviceatlas.ask.answerer import QuestionAnswerer, is_onboarding_question
from serviceatlas.ask.retriever import WikiRetriever, _split_sections
from serviceatlas.ingest import ingest
from serviceatlas.store import MetadataStore


def test_split_sections():
    text = "# Title\nintro\n## A\nbody a\n## B\nbody b\n"
    secs = _split_sections("p.md", text)
    headings = {h for h, _ in secs}
    assert "A" in headings and "B" in headings


def test_retriever_prefers_wiki(config):
    config.docs_dir.mkdir(parents=True, exist_ok=True)
    (config.docs_dir / "service-overview.md").write_text(
        "# Service Overview\n## Summary\nThe App class runs the database query loop.\n",
        encoding="utf-8",
    )
    store = MetadataStore(config.db_path)
    ingest(store, str(config.root))
    retr = WikiRetriever(config.docs_dir, store)
    result = retr.retrieve("How does the App database work?")
    store.close()
    assert result.sections
    assert result.sections[0].page == "service-overview.md"


def test_retriever_fallback_to_chunks(config):
    # No wiki pages -> must fall back to source chunks.
    store = MetadataStore(config.db_path)
    ingest(store, str(config.root))
    retr = WikiRetriever(config.docs_dir, store)
    result = retr.retrieve("Database class query")
    store.close()
    assert result.used_fallback
    assert result.chunks


def test_onboarding_detection():
    assert is_onboarding_question("generate an onboarding doc")
    assert not is_onboarding_question("how does redis work")


def test_answerer_with_mock(config):
    store = MetadataStore(config.db_path)
    ingest(store, str(config.root))
    answerer = QuestionAnswerer(config, store, dry_run=True)
    answer = answerer.answer("Database class query")
    store.close()
    assert "Source References" in answer.render()
