from serviceatlas.ask.answerer import QuestionAnswerer, is_onboarding_question
from serviceatlas.ask.retriever import _split_sections
from serviceatlas.ingest import ingest
from serviceatlas.store import MetadataStore


def test_split_sections():
    secs = _split_sections("p.md", "# Title\nintro\n## A\nbody a\n## B\nbody b\n")
    assert {"A", "B"} <= {h for h, _ in secs}


def test_onboarding_detection():
    assert is_onboarding_question("generate an onboarding doc")
    assert not is_onboarding_question("how does redis work")


def test_without_a_model_the_matching_places_are_listed(config):
    with MetadataStore(config.db_path) as store:
        ingest(store, str(config.root))
        text = QuestionAnswerer(config, store).answer("Database class query").render()
    assert "No model configured" in text
    assert "src/db.py:L1-L5" in text


def test_citations_from_generated_pages_do_not_reach_the_model(config):
    """[S1] on a page means that page's source, not the first source of this question."""
    config.docs_dir.mkdir(parents=True)
    (config.docs_dir / "runbook.md").write_text("## Database\nThe Database class is slow `[S1]`.\n")
    prompts = []

    class Client:
        def complete(self, system, user):
            prompts.append(user)
            return "ok"

    with MetadataStore(config.db_path) as store:
        ingest(store, str(config.root))
        QuestionAnswerer(config, store, client=Client()).answer("Database class query")
    context = prompts[0].split("Wiki context:")[1].split("Sources:")[0]
    assert "The Database class is slow" in context
    assert "[S1]" not in context
