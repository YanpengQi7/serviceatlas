"""Write the generated docs from the stored graph and signals."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from serviceatlas.config import Config
from serviceatlas.graph.depgraph import build_graph
from serviceatlas.observability import coverage_from_store
from serviceatlas.store import MetadataStore
from serviceatlas.wiki import markers

# Name of the page -> its title. The file is called like the page.
PAGES = {
    "dependencies": "Dependencies",
    "observability": "Observability coverage",
}


class DocExistsError(RuntimeError):
    """A file we did not write is in the way."""


@dataclass
class PageResult:
    name: str
    path: Path


class WikiCompiler:
    """Generates the pages and keeps what people wrote around them."""

    def __init__(self, config: Config, store: MetadataStore, dry_run: bool = False):
        self.config = config
        self.store = store
        self.dry_run = dry_run

    def _body(self, name: str) -> str:
        if name == "observability":
            return "## Coverage\n" + coverage_from_store(self.store).to_markdown()
        return "## Found in the code\n" + build_graph(self.store).to_markdown()

    def _write(self, out_path: Path, title: str, body: str) -> None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.exists():
            existing = out_path.read_text(encoding="utf-8")
            if markers.has_markers(existing):
                out_path.write_text(markers.replace_generated(existing, body), encoding="utf-8")
                return
            raise DocExistsError(
                f"{out_path} exists and has no ServiceAtlas markers, so it is not overwritten. "
                "Move or delete it first."
            )
        out_path.write_text(markers.full_page(title, body), encoding="utf-8")

    def build(self, only: list[str] | None = None) -> list[PageResult]:
        """Build all pages, or only the named ones."""
        results = []
        for name in PAGES if only is None else only:
            path = self.config.docs_dir / f"{name}.md"
            if self.dry_run:
                print(f"Would write {path}")
            else:
                self._write(path, PAGES[name], self._body(name))
            results.append(PageResult(name, path))
        return results
