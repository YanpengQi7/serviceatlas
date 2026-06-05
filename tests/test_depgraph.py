from serviceatlas.graph.depgraph import build_graph
from serviceatlas.ingest import ingest
from serviceatlas.store import MetadataStore


def test_graph_resolves_internal_and_external(tmp_repo):
    store = MetadataStore(tmp_repo / ".serviceatlas" / "db.sqlite")
    ingest(store, str(tmp_repo))
    graph = build_graph(store)

    # src/app.py imports src.db -> resolves to src/db.py
    assert "src/db.py" in graph.internal.get("src/app.py", set())
    # external systems detected
    systems = graph.systems()
    assert ("cache", "Redis") in systems
    assert ("db", "PostgreSQL") in systems
    store.close()


def test_graph_markdown(tmp_repo):
    store = MetadataStore(tmp_repo / ".serviceatlas" / "db.sqlite")
    ingest(store, str(tmp_repo))
    md = build_graph(store).to_markdown()
    assert "External systems" in md
    assert "Redis" in md
    store.close()
