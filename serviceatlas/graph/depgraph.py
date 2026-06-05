"""Build a module dependency + data-flow graph from stored deps.

Edges come in two flavours:

* **internal** — ``src_path`` imports another file in the repo (resolved from
  the raw import string to a real path when possible).
* **external** — ``src_path`` touches a DB / cache / queue / HTTP system.

The resulting graph feeds the Service Map page, request-chain answers, and
PR-impact analysis.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath

from serviceatlas.store import Dep, MetadataStore


@dataclass
class Graph:
    """A lightweight directed graph over file paths + external systems."""

    # path -> set of internal paths it depends on
    internal: dict[str, set[str]] = field(default_factory=dict)
    # path -> set of (kind, target) external systems it touches
    external: dict[str, set[tuple[str, str]]] = field(default_factory=dict)

    def add_internal(self, src: str, dst: str) -> None:
        if src == dst:
            return
        self.internal.setdefault(src, set()).add(dst)

    def add_external(self, src: str, kind: str, target: str) -> None:
        self.external.setdefault(src, set()).add((kind, target))

    def dependents_of(self, path: str) -> set[str]:
        """Return files that import the given path (reverse edges)."""
        return {src for src, dsts in self.internal.items() if path in dsts}

    def systems(self) -> set[tuple[str, str]]:
        """All distinct external systems referenced anywhere."""
        out: set[tuple[str, str]] = set()
        for vals in self.external.values():
            out |= vals
        return out

    def to_markdown(self) -> str:
        """Render the graph as compact Markdown for use in LLM context."""
        lines: list[str] = []
        if self.systems():
            lines.append("External systems:")
            for kind, target in sorted(self.systems()):
                users = sorted(
                    src for src, vals in self.external.items() if (kind, target) in vals
                )
                lines.append(f"- {target} ({kind}) <- {', '.join(users)}")
        if self.internal:
            lines.append("")
            lines.append("Internal dependencies (file -> imports):")
            for src in sorted(self.internal):
                dsts = sorted(self.internal[src])
                if dsts:
                    lines.append(f"- {src} -> {', '.join(dsts)}")
        return "\n".join(lines) if lines else "No dependency edges detected."


def _candidate_paths(known: set[str]) -> dict[str, str]:
    """Map module-ish keys (stem, dotted module) to real repo paths."""
    index: dict[str, str] = {}
    for path in known:
        p = PurePosixPath(path)
        stem = p.stem
        index.setdefault(stem, path)
        # dotted python-style module: a/b/c.py -> a.b.c
        dotted = path.rsplit(".", 1)[0].replace("/", ".")
        index.setdefault(dotted, path)
        # also index the path without extension
        index.setdefault(path.rsplit(".", 1)[0], path)
    return index


def _resolve_import(raw: str, src_path: str, index: dict[str, str]) -> str | None:
    """Best-effort resolution of an import string to an internal file path."""
    candidates: list[str] = []

    # JS/TS relative import: './foo', '../bar/baz'
    if raw.startswith("."):
        base = PurePosixPath(src_path).parent
        target = (base / raw).as_posix()
        # normalise '..' segments
        target = PurePosixPath(target).as_posix()
        candidates.append(target)
        candidates.append(target.rsplit("/", 1)[-1])  # bare stem
    else:
        candidates.append(raw)
        candidates.append(raw.replace("/", "."))
        candidates.append(raw.split("/")[-1])
        candidates.append(raw.split(".")[-1])

    for cand in candidates:
        if cand in index:
            return index[cand]
    return None


def build_graph(store: MetadataStore) -> Graph:
    """Construct a :class:`Graph` from the deps stored during ingest."""
    deps: list[Dep] = store.get_deps()
    known_paths = {f.path for f in store.get_files()}
    index = _candidate_paths(known_paths)

    graph = Graph()
    for dep in deps:
        if dep.kind == "import":
            resolved = _resolve_import(dep.target, dep.src_path, index)
            if resolved and resolved in known_paths:
                graph.add_internal(dep.src_path, resolved)
        else:
            graph.add_external(dep.src_path, dep.kind, dep.target)
    return graph
