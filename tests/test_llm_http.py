"""The model path end to end, against a local server that speaks the OpenAI format."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from serviceatlas.config import load_config
from serviceatlas.llm.client import LLMError, get_client


@pytest.fixture
def server():
    pytest.importorskip("openai")
    requests = []

    class Handler(BaseHTTPRequestHandler):
        status = 200

        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            body = json.dumps({
                "id": "x", "object": "chat.completion", "created": 0, "model": "m",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": "hello [S1]"}}],
            }).encode()
            self.send_response(self.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}/v1", requests, Handler
    httpd.shutdown()


def _client(monkeypatch, tmp_path, url):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("OPENAI_BASE_URL", url)
    monkeypatch.delenv("SERVICEATLAS_LLM", raising=False)
    return get_client(load_config(tmp_path))


def test_request_and_answer(server, monkeypatch, tmp_path):
    url, requests, _ = server
    assert _client(monkeypatch, tmp_path, url).complete("sys", "user") == "hello [S1]"
    assert [m["role"] for m in requests[0]["messages"]] == ["system", "user"]


def test_http_error_becomes_a_message(server, monkeypatch, tmp_path):
    url, _, handler = server
    handler.status = 401
    with pytest.raises(LLMError):
        _client(monkeypatch, tmp_path, url).complete("sys", "user")


def test_off_without_key_or_when_switched_off(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert get_client(load_config(tmp_path)) is None
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("SERVICEATLAS_LLM", "off")
    assert get_client(load_config(tmp_path)) is None
