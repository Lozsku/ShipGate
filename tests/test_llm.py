"""Unit tests for the live model backends (no network, no API key needed).

A local HTTP server stands in for the provider, so the full request and
response path of each client runs, including headers, URL and parsing.
"""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from taskfactory import llm  # noqa: E402

@pytest.fixture
def fake_server():
    """Start a server that records each request and answers with `reply`."""
    state = {"requests": [], "reply": {}, "status": 200}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            state["requests"].append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
            payload = json.dumps(state["reply"]).encode()
            self.send_response(state["status"])
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    state["url"] = f"http://127.0.0.1:{server.server_port}"
    yield state
    server.shutdown()


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "TASKFACTORY_MODEL",
                 "ANTHROPIC_BASE_URL", "GEMINI_BASE_URL", "HTTP_PROXY", "HTTPS_PROXY",
                 "http_proxy", "https_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")


def test_make_client_rejects_unknown_backend():
    with pytest.raises(llm.LLMError, match="unknown llm"):
        llm.make_client("other")


@pytest.mark.parametrize("backend", ["anthropic", "gemini"])
def test_missing_key_is_a_clear_error(backend):
    with pytest.raises(llm.LLMError, match="TASKFACTORY_MODEL"):
        llm.make_client(backend)


def test_gemini_round_trip(fake_server, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("TASKFACTORY_MODEL", "models/gemini-test")
    monkeypatch.setenv("GEMINI_BASE_URL", fake_server["url"])
    fake_server["reply"] = {
        "candidates": [{
            "content": {"role": "model", "parts": [
                {"text": "thinking about it", "thought": True},
                {"text": "<spec>"}, {"text": "hello</spec>"},
            ]},
            "finishReason": "STOP",
        }],
        "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 7},
        "modelVersion": "gemini-test-001",
    }
    client = llm.make_client("gemini")
    text = client.complete("SYSTEM", "PROMPT", max_tokens=123)

    assert text == "<spec>hello</spec>"
    assert llm.extract_tagged(text, "spec") == "hello"
    req = fake_server["requests"][0]
    assert req["path"] == "/v1beta/models/gemini-test:generateContent"
    assert req["headers"]["x-goog-api-key"] == "test-key"
    assert req["body"]["systemInstruction"] == {"parts": [{"text": "SYSTEM"}]}
    assert req["body"]["contents"] == [{"role": "user", "parts": [{"text": "PROMPT"}]}]
    assert req["body"]["generationConfig"] == {"maxOutputTokens": 123}
    assert client.calls[0]["provider"] == "gemini"
    assert client.calls[0]["model"] == "gemini-test-001"
    assert (client.calls[0]["input_tokens"], client.calls[0]["output_tokens"]) == (11, 7)


def test_gemini_accepts_google_api_key(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "k")
    monkeypatch.setenv("TASKFACTORY_MODEL", "m")
    assert isinstance(llm.make_client("gemini"), llm.GeminiClient)


def test_gemini_blocked_prompt_raises():
    with pytest.raises(llm.LLMError, match="SAFETY"):
        llm.GeminiClient.parse({"promptFeedback": {"blockReason": "SAFETY"}})


def test_gemini_empty_answer_raises():
    data = {"candidates": [{"content": {"parts": []}, "finishReason": "MAX_TOKENS"}]}
    with pytest.raises(llm.LLMError, match="MAX_TOKENS"):
        llm.GeminiClient.parse(data)


def test_anthropic_round_trip(fake_server, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("TASKFACTORY_MODEL", "claude-test")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", fake_server["url"])
    fake_server["reply"] = {
        "model": "claude-test",
        "content": [{"type": "text", "text": '{"candidates": []}'}],
        "usage": {"input_tokens": 5, "output_tokens": 3},
    }
    client = llm.make_client("anthropic")
    text = client.complete("SYSTEM", "PROMPT", max_tokens=50)

    assert llm.extract_json(text) == {"candidates": []}
    req = fake_server["requests"][0]
    assert req["path"] == "/v1/messages"
    assert req["headers"]["x-api-key"] == "test-key"
    assert req["body"]["system"] == "SYSTEM"
    assert req["body"]["messages"] == [{"role": "user", "content": "PROMPT"}]
    assert client.calls[0]["provider"] == "anthropic"


def test_client_error_is_not_retried(fake_server, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "bad")
    monkeypatch.setenv("TASKFACTORY_MODEL", "m")
    monkeypatch.setenv("GEMINI_BASE_URL", fake_server["url"])
    fake_server["status"] = 400
    fake_server["reply"] = {"error": {"message": "API key not valid"}}
    with pytest.raises(llm.LLMError, match="gemini API error 400"):
        llm.make_client("gemini").complete("s", "p")
    assert len(fake_server["requests"]) == 1
