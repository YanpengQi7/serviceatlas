"""Tiny keyword-overlap scoring shared by the compiler and the ask retriever.

Deterministic and dependency-free: tokenise, count overlap with a query/keyword
set, with a small boost for path matches. Good enough for MVP ranking.
"""

from __future__ import annotations

import re

_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]+")


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text)]


def score(query_terms: set[str], text: str, path: str = "") -> float:
    """Score ``text`` (optionally with its ``path``) against query terms."""
    if not query_terms:
        return 0.0
    tokens = tokenize(text)
    if not tokens:
        return 0.0
    counts: dict[str, int] = {}
    for tok in tokens:
        if tok in query_terms:
            counts[tok] = counts.get(tok, 0) + 1
    overlap = sum(counts.values())
    distinct = len(counts)
    path_bonus = sum(2 for term in query_terms if term in path.lower())
    # Reward distinct-term coverage more than raw frequency.
    return distinct * 3 + overlap + path_bonus
