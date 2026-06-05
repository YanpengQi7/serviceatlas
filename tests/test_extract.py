from serviceatlas.scan.extract import detect_language, extract


def test_detect_language():
    assert detect_language("main.py") == "python"
    assert detect_language("Dockerfile") == "dockerfile"
    assert detect_language("a.tsx") == "typescript"
    assert detect_language("go.mod") == "text"


def test_extract_python_routes_and_systems():
    content = (
        "import redis\n"
        "from fastapi import FastAPI\n"
        "app = FastAPI()\n"
        "@app.get('/health')\n"
        "def health():\n"
        "    return {}\n"
        "@app.post('/notes')\n"
        "def create():\n"
        "    return {}\n"
    )
    ex = extract(content, "python")
    assert "GET /health" in ex.routes
    assert "POST /notes" in ex.routes
    assert ("cache", "Redis") in ex.systems
    assert "health" in ex.functions


def test_extract_skips_symbols_for_config():
    ex = extract("redis_url: redis://x\n", "yaml")
    assert ex.classes == []
    assert ("cache", "Redis") in ex.systems
