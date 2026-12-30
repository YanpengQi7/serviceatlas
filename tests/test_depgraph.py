from serviceatlas.graph.depgraph import build_graph
from serviceatlas.ingest import ingest
from serviceatlas.store import MetadataStore


def _graph(root, files):
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    with MetadataStore(root / ".serviceatlas" / "db.sqlite") as store:
        ingest(store, str(root))
        return build_graph(store)


def test_python_imports(tmp_path):
    graph = _graph(tmp_path, {
        "src/app/__init__.py": "",
        "src/app/db.py": "",
        "src/app/a.py": "from . import db\n",
        "src/app/b.py": "from app.db import x\n",
        "src/app/sub/c.py": "from ..db import x\n",
    })
    assert graph.dependents_of("src/app/db.py") == {"src/app/a.py", "src/app/b.py", "src/app/sub/c.py"}


def test_standard_library_is_not_a_local_file(tmp_path):
    graph = _graph(tmp_path, {"app/utils/datetime.py": "", "app/utils/x.py": "import datetime\n"})
    assert graph.dependents_of("app/utils/datetime.py") == set()


def test_javascript_imports(tmp_path):
    graph = _graph(tmp_path, {
        "src/prop-types.js": "",
        "src/services/auth/index.ts": "",
        "src/pages/a.jsx": 'import PropTypes from "prop-types";\nimport { x } from "../services/auth";\n',
        "src/pages/b.ts": 'import {\n  x,\n} from "@/services/auth";\n',
    })
    assert graph.dependents_of("src/prop-types.js") == set()
    assert graph.dependents_of("src/services/auth/index.ts") == {"src/pages/a.jsx", "src/pages/b.ts"}


def test_go_import_block(tmp_path):
    graph = _graph(tmp_path, {
        "internal/db/db.go": "package db\n",
        "cmd/main.go": 'package main\n\nimport (\n\t"net/http"\n\n\t"github.com/o/r/internal/db"\n)\n',
        "http/http.go": "package http\n",
    })
    assert graph.internal["cmd/main.go"] == {"internal/db/db.go"}


def test_external_systems(tmp_path):
    graph = _graph(tmp_path, {
        "app/cache.py": "import redis\n",
        "k8s.yaml": "resources:\n  requests:\n    cpu: 100m\n",
        "README.md": "MySQL and Kafka\n",
        "tests/test_x.py": "import pymongo\n",
    })
    assert graph.systems() == {("cache", "Redis")}
    assert "Redis (cache), named in `app/cache.py`" in graph.to_markdown()
