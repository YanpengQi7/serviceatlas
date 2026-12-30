"""Symbol, import and external-system extraction.

Python imports come from the syntax tree; everything else is pattern matching
and therefore approximate.
"""

from __future__ import annotations

import ast
import re
import warnings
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
_PY_IMPORT = re.compile(r"^[ \t]*(?:import[ \t]+([\w.]+)|from[ \t]+([\w.]+)[ \t]+import)", re.M)
_JS_IMPORTS = [
    re.compile(r"""\b(?:import|require)\s*\(\s*['"]([^'"]+)['"]"""),     # import("x"), require("x")
    re.compile(r"""^\s*import\s+['"]([^'"]+)['"]""", re.M),               # import "x"
    re.compile(r"""^\s*(?:import|export)\b[^'";]*?\bfrom\s*['"]([^'"]+)['"]""", re.M),
]
_JAVA_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)", re.M)
_GO_IMPORT = re.compile(r'^\s*import\s+(?:[\w.]+\s+)?"([^"]+)"', re.M)
_GO_IMPORT_BLOCK = re.compile(r"^\s*import\s*\((.*?)^\s*\)", re.M | re.S)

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
# (pattern, kind, target label), searched in code and config of the service.
_SYSTEM_SIGNALS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\bredis\b", re.I), "cache", "Redis"),
    (re.compile(r"\bmemcache", re.I), "cache", "Memcached"),
    (re.compile(r"\b(psycopg\d?|postgres(ql)?|asyncpg|pgx|lib/pq)\b|\bpg\.Pool\b", re.I), "db", "PostgreSQL"),
    (re.compile(r"\b(mysql\w*|mariadb|pymysql)\b", re.I), "db", "MySQL"),
    (re.compile(r"\bsqlite3?\b", re.I), "db", "SQLite"),
    (re.compile(r"\b(mongoose|pymongo|mongodb)\b", re.I), "db", "MongoDB"),
    (re.compile(r"\b(sqlalchemy|@prisma/client|typeorm|sequelize|gorm)\b", re.I), "db", "Database (ORM)"),
    (re.compile(r"\b(kafka\w*|confluent_kafka)\b", re.I), "queue", "Kafka"),
    (re.compile(r"\b(rabbitmq|amqplib|amqp|pika)\b", re.I), "queue", "RabbitMQ"),
    (re.compile(r"\b(celery|bullmq|sidekiq|sqs)\b", re.I), "queue", "Task queue"),
]
_HTTP_CLIENT = re.compile(
    r"^\s*(import|from)\s+(requests|httpx|aiohttp)\b|\baxios\b|\bfetch\(|\bhttp\.(Client|Get|Post)\b"
    r"|\bHttpClient\b", re.M)
_CODE = ("python", "typescript", "javascript", "java", "go")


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


def _python_imports(content: str) -> list[str]:
    """Absolute and relative modules; ``from a import b`` gives ``a`` and ``a.b``."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(content)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return [a or b for a, b in _PY_IMPORT.findall(content)]
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = "." * node.level + (node.module or "")
            joiner = "" if base.endswith(".") else "."
            found.append(base)
            found += [f"{base}{joiner}{alias.name}" for alias in node.names if alias.name != "*"]
    return found


def extract_imports(content: str, language: str) -> list[str]:
    found: list[str] = []
    if language == "python":
        found = _python_imports(content)
    elif language in ("javascript", "typescript"):
        found = [m for pattern in _JS_IMPORTS for m in pattern.findall(content)]
    elif language == "java":
        found = _JAVA_IMPORT.findall(content)
    elif language == "go":
        found = _GO_IMPORT.findall(content)
        for block in _GO_IMPORT_BLOCK.findall(content):
            found += re.findall(r'"([^"]+)"', block)
    return list(dict.fromkeys(found))


def extract(content: str, language: str) -> Extraction:
    """Extract symbols, routes, and external systems from file content."""
    ex = Extraction()
    if language not in ("markdown", "text"):
        ex.systems = [(kind, target) for pat, kind, target in _SYSTEM_SIGNALS if pat.search(content)]
    if language not in _CODE:
        return ex
    if _HTTP_CLIENT.search(content):
        ex.systems.append(("http", "HTTP client"))

    ex.imports = extract_imports(content, language)
    ex.classes = _collect(_CLASS_PATTERNS, content)
    ex.functions = _collect(_FUNCTION_PATTERNS, content)
    ex.routes = list(dict.fromkeys(
        f"{m.group(1).upper()} {m.group(2)}" for pat in _ROUTE_PATTERNS for m in pat.finditer(content)
    ))
    return ex
