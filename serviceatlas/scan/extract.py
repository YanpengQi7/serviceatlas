"""Regex-based symbol and dependency extraction.

This is intentionally heuristic (no AST). The goal is "good enough" signal to
seed the wiki and dependency graph across several languages. The LLM later
refines these into prose; we only need approximate structure here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# --- language detection ------------------------------------------------
EXT_LANGUAGE = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".java": "java",
    ".go": "go",
    ".md": "markdown",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".json": "json",
    ".toml": "toml",
    ".tf": "terraform",
    ".tfvars": "terraform",
}


def detect_language(filename: str) -> str:
    if filename == "Dockerfile" or filename.startswith("Dockerfile"):
        return "dockerfile"
    for ext, lang in EXT_LANGUAGE.items():
        if filename.endswith(ext):
            return lang
    return "text"


# --- symbol patterns ---------------------------------------------------
_IMPORT_PATTERNS = [
    re.compile(r"^\s*import\s+([\w\.]+)", re.M),                       # py / java / go
    re.compile(r"^\s*from\s+([\w\.]+)\s+import", re.M),               # py
    re.compile(r"""(?:import|require)\s*\(?\s*['"]([^'"]+)['"]""", re.M),  # js/ts
    re.compile(r"""^\s*import\s+.*?from\s+['"]([^'"]+)['"]""", re.M),  # es modules
]

_CLASS_PATTERNS = [
    re.compile(r"^\s*class\s+(\w+)", re.M),                            # py/java/ts
    re.compile(r"^\s*(?:export\s+)?(?:abstract\s+)?class\s+(\w+)", re.M),
    re.compile(r"^\s*type\s+(\w+)\s+struct", re.M),                    # go structs
]

_FUNCTION_PATTERNS = [
    re.compile(r"^\s*def\s+(\w+)", re.M),                              # py
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?(\w+)", re.M),           # go
    re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+(\w+)", re.M),  # js/ts
    re.compile(r"^\s*(?:public|private|protected|static|\s)+[\w<>\[\]]+\s+(\w+)\s*\(", re.M),  # java
]

# --- route / endpoint patterns ----------------------------------------
_ROUTE_PATTERNS = [
    # FastAPI / Flask decorators: @app.get("/x"), @router.post('/y')
    re.compile(r"""@\w+\.(get|post|put|patch|delete|route)\s*\(\s*['"]([^'"]+)['"]""", re.I),
    # Express / Koa: app.get('/x', ...), router.post("/y", ...)
    re.compile(r"""\b\w+\.(get|post|put|patch|delete|use)\s*\(\s*['"]([^'"]+)['"]""", re.I),
    # Spring: @GetMapping("/x"), @RequestMapping(...)
    re.compile(r"""@(Get|Post|Put|Patch|Delete|Request)Mapping\s*\(\s*['"]([^'"]+)['"]""", re.I),
]

# --- external system signals ------------------------------------------
# Map a regex (matched against file content) to (kind, target label).
_SYSTEM_SIGNALS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\bredis\b", re.I), "cache", "Redis"),
    (re.compile(r"\bmemcache", re.I), "cache", "Memcached"),
    (re.compile(r"\b(psycopg|postgres|pg\.Pool|asyncpg)\b", re.I), "db", "PostgreSQL"),
    (re.compile(r"\b(mysql|mariadb)\b", re.I), "db", "MySQL"),
    (re.compile(r"\b(sqlite3|sqlite)\b", re.I), "db", "SQLite"),
    (re.compile(r"\b(mongoose|pymongo|mongodb)\b", re.I), "db", "MongoDB"),
    (re.compile(r"\b(sqlalchemy|prisma|typeorm|sequelize|gorm)\b", re.I), "db", "Database (ORM)"),
    (re.compile(r"\b(kafka|confluent)\b", re.I), "queue", "Kafka"),
    (re.compile(r"\b(rabbitmq|amqp|pika)\b", re.I), "queue", "RabbitMQ"),
    (re.compile(r"\b(celery|bull|sidekiq|sqs)\b", re.I), "queue", "Task queue"),
    (re.compile(r"\b(requests|httpx|axios|fetch|http\.Client)\b"), "http", "HTTP client"),
]


@dataclass
class Extraction:
    """Result of running extractors over one file's content."""

    imports: list[str] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    functions: list[str] = field(default_factory=list)
    routes: list[str] = field(default_factory=list)
    # (kind, target) pairs, e.g. ("cache", "Redis").
    systems: list[tuple[str, str]] = field(default_factory=list)


def _collect(patterns: list[re.Pattern[str]], text: str, group: int = 1) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for pat in patterns:
        for m in pat.finditer(text):
            val = m.group(group)
            if val and val not in seen:
                seen.add(val)
                found.append(val)
    return found


def extract(content: str, language: str) -> Extraction:
    """Extract symbols, routes, and external-system signals from file content."""

    ex = Extraction()

    if language in ("markdown", "json", "yaml", "toml", "terraform", "text"):
        # Still detect external systems in config/docs; skip code symbols.
        ex.systems = _detect_systems(content)
        return ex

    ex.imports = _collect(_IMPORT_PATTERNS, content)
    ex.classes = _collect(_CLASS_PATTERNS, content)
    ex.functions = _collect(_FUNCTION_PATTERNS, content)

    routes: list[str] = []
    seen_routes: set[str] = set()
    for pat in _ROUTE_PATTERNS:
        for m in pat.finditer(content):
            method, path = m.group(1).upper(), m.group(2)
            label = f"{method} {path}"
            if label not in seen_routes:
                seen_routes.add(label)
                routes.append(label)
    ex.routes = routes

    ex.systems = _detect_systems(content)
    return ex


def _detect_systems(content: str) -> list[tuple[str, str]]:
    systems: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for pat, kind, target in _SYSTEM_SIGNALS:
        if pat.search(content):
            key = (kind, target)
            if key not in seen:
                seen.add(key)
                systems.append(key)
    return systems
