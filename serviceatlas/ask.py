"""Find the places in the code that match the words of a question."""

from __future__ import annotations

from serviceatlas.store import MetadataStore
from serviceatlas.textscore import score, tokenize

MAX_PLACES = 8


def matching_places(store: MetadataStore, question: str) -> list[str]:
    """``path:Lstart-Lend`` of the best matches, best first."""
    terms = set(tokenize(question))
    scored = [(score(terms, c.content, c.path), c) for c in store.get_chunks()]
    scored = sorted((sc for sc in scored if sc[0] > 0), key=lambda sc: sc[0], reverse=True)
    return [f"{c.path}:L{c.start_line}-L{c.end_line}" for _s, c in scored[:MAX_PLACES]]
