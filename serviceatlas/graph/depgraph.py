"""Build a module dependency graph from stored deps.

Edges come in two flavours:

* **internal** — ``src_path`` imports another file in the repo (resolved from
  the raw import string to a real path when possible).
* **external** — ``src_path`` touches a DB / cache / queue / HTTP system.

Only direct imports are followed.
"""

from __future__ import annotations

import posixpath
import sys
from collections import Counter
from dataclasses import dataclass, field

from serviceatlas.scan.paths import is_test
from serviceatlas.store import MetadataStore

MAX_USERS = 8
MAX_FILES = 15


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
        """External systems with the files that name them, and the most imported files."""
        lines: list[str] = []
        if self.systems():
            lines += ["External systems:", ""]
            for kind, target in sorted(self.systems()):
                users = sorted(
                    src for src, vals in self.external.items() if (kind, target) in vals
                )
                more = f" and {len(users) - MAX_USERS} more files" if len(users) > MAX_USERS else ""
                shown = ", ".join(f"`{u}`" for u in users[:MAX_USERS])
                lines.append(f"- {target} ({kind}), named in {shown}{more}")
        counts = Counter(dst for src, dsts in self.internal.items() if not is_test(src) for dst in dsts)
        if counts:
            lines += ["", "Most imported files:", ""]
            ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
            lines += [f"- `{path}`: imported by {n} file{'s' if n > 1 else ''}" for path, n in ranked[:MAX_FILES]]
        return "\n".join(lines) if lines else "Nothing found."


_JS_EXTS = (".ts", ".tsx", ".js", ".jsx")


class _Resolver:
    """Resolve an import string to files in the repo.

    An import that does not clearly name a file here is left out: a missing
    edge is better than ``import datetime`` pointing at ``utils/datetime.py``.
    """

    def __init__(self, paths: set[str]):
        self.paths = paths
        self.by_name: dict[str, list[str]] = {}
        self.go_dirs: dict[str, list[str]] = {}
        for path in sorted(paths):
            self.by_name.setdefault(path.rsplit("/", 1)[-1], []).append(path)
            if path.endswith(".go") and not path.endswith("_test.go"):
                self.go_dirs.setdefault(posixpath.dirname(path), []).append(path)

    def resolve(self, raw: str, src: str) -> list[str]:
        if src.endswith(".py"):
            return self._python(raw, src)
        if src.endswith(_JS_EXTS):
            return self._javascript(raw, src)
        if src.endswith(".java"):
            return self._unique_suffix([raw.replace(".", "/") + ".java"])
        if src.endswith(".go"):
            return self._go(raw)
        return []

    def _first(self, candidates: list[str]) -> list[str]:
        return next(([c] for c in candidates if c in self.paths), [])

    def _unique_suffix(self, suffixes: list[str]) -> list[str]:
        """The one file whose path ends with a suffix; nothing if ambiguous."""
        for suffix in suffixes:
            hits = [p for p in self.by_name.get(suffix.rsplit("/", 1)[-1], [])
                    if p == suffix or p.endswith("/" + suffix)]
            if hits:
                return hits if len(hits) == 1 else []
        return []

    def _python(self, raw: str, src: str) -> list[str]:
        here = posixpath.dirname(src)
        module = raw.lstrip(".")
        rel = module.replace(".", "/")
        level = len(raw) - len(module)
        if level:
            for _ in range(level - 1):
                here = posixpath.dirname(here)
            base = posixpath.join(here, rel) if rel else here
            return self._first([f"{base}.py", posixpath.join(base, "__init__.py")])
        # Beside the importing file (scripts), then from the root, then below a
        # source root such as src/. A single name is too ambiguous for the last.
        found = self._first([f"{rel}.py", f"{rel}/__init__.py"])
        if not found and "/" in rel:
            found = self._unique_suffix([f"{rel}.py", f"{rel}/__init__.py"])
        if not found and raw.split(".")[0] not in sys.stdlib_module_names:
            found = self._first([posixpath.join(here, f"{rel}.py")])
        return found

    def _javascript(self, raw: str, src: str) -> list[str]:
        if raw.startswith("."):
            base = posixpath.normpath(posixpath.join(posixpath.dirname(src), raw))
            return self._first(self._js_files(base))
        if raw.startswith(("@/", "~/")):  # the usual alias for the source root
            return self._unique_suffix(self._js_files(raw[2:]))
        return []

    @staticmethod
    def _js_files(base: str) -> list[str]:
        stem = base[:-3] if base.endswith(".js") else base  # TypeScript writes ./x.js for x.ts
        return [base, *(stem + ext for ext in _JS_EXTS), *(f"{base}/index{ext}" for ext in _JS_EXTS)]

    def _go(self, raw: str) -> list[str]:
        """A Go import names a package, so it maps to every file in a directory."""
        parts = raw.split("/")
        if "." not in parts[0]:
            return []  # standard library
        for start in range(1, len(parts)):
            files = self.go_dirs.get("/".join(parts[start:]))
            if files:
                return files
        return []


def build_graph(store: MetadataStore, extra_paths: set[str] | None = None) -> Graph:
    """Construct a :class:`Graph` from the deps stored during ingest.

    ``extra_paths`` are files that are gone from disk (deleted by the change
    set) but may still be imported.
    """
    known = {f.path for f in store.get_files()} | (extra_paths or set())
    resolver = _Resolver(known)
    graph = Graph()
    for dep in store.get_deps():
        if dep.kind == "import":
            for path in resolver.resolve(dep.target, dep.src_path):
                graph.add_internal(dep.src_path, path)
        else:
            graph.add_external(dep.src_path, dep.kind, dep.target)
    return graph
