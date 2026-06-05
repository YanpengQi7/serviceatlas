# Contributing to ServiceAtlas

Thanks for your interest in improving ServiceAtlas!

## Development setup

```bash
git clone https://github.com/YanpengQi7/serviceatlas
cd serviceatlas
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Before opening a PR

```bash
ruff check .        # lint
pytest              # tests
```

The full pipeline runs offline with the mock client, so you can develop without
an API key (signal detection, blast radius, and citations are all real):

```bash
cd examples/sample-service
SERVICEATLAS_LLM=mock serviceatlas init
SERVICEATLAS_LLM=mock serviceatlas scan
SERVICEATLAS_LLM=mock serviceatlas generate
SERVICEATLAS_LLM=mock serviceatlas impact --since main
```

## Design principles

- **Simple storage** — SQLite + Markdown files. No ORM, no web server, no frontend.
- **No heavy frameworks** — no LangChain / agent frameworks.
- **Citations are sacred** — the model may cite only provided source IDs, and all
  citations are validated against real files. Never let it invent paths or lines.
- **Deterministic where it counts** — reliability signals, blast radius, and the
  impact "sensitive areas" table are computed from evidence, not generated. The
  LLM only reasons on top of what it is handed.
- **Human edits are preserved** — only content inside the `SERVICEATLAS:START/END`
  markers is owned by the tool.
- **Readable in 10 minutes** — favour clear, modular code over clever abstractions.

## Where things live

- Reliability signal patterns — [`serviceatlas/scan/reliability.py`](serviceatlas/scan/reliability.py)
- PR reliability impact — [`serviceatlas/update/impact.py`](serviceatlas/update/impact.py)
- Generated doc set — `PageSpec` entries in [`serviceatlas/llm/prompts.py`](serviceatlas/llm/prompts.py)
- Citation validation — [`serviceatlas/wiki/citations.py`](serviceatlas/wiki/citations.py)
