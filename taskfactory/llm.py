"""Model access.

Three backends behind one interface, ``complete(system, prompt) -> str``:

* ``anthropic``: calls the Anthropic Messages API over HTTPS with only the
  standard library. Needs ANTHROPIC_API_KEY and TASKFACTORY_MODEL (the model id
  to use). ANTHROPIC_BASE_URL is honoured if set.
* ``gemini``: calls the Google Gemini API (``generateContent``) the same way.
  Needs GEMINI_API_KEY (or GOOGLE_API_KEY) and TASKFACTORY_MODEL.
  GEMINI_BASE_URL is honoured if set.
* ``replay``: returns the generations recorded under ``cache/``. This makes the
  whole pipeline repeatable without network access to a model, which is what
  judges running it in a clean Docker environment need.

Every live response that passes validation is written back to ``cache/`` in
the same layout, so a live run can be replayed later byte for byte.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request


class LLMError(RuntimeError):
    pass


RETRY_CODES = (429, 500, 502, 503, 504, 529)


class _HTTPClient:
    """Shared POST-with-retries for the live backends."""

    provider = ""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def _post(self, url: str, body: dict, headers: dict) -> dict:
        req = urllib.request.Request(
            url, data=json.dumps(body).encode(), headers={"content-type": "application/json", **headers}
        )
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=600) as resp:
                    return json.loads(resp.read())
            except urllib.error.HTTPError as e:
                if e.code in RETRY_CODES and attempt < 4:
                    time.sleep(2 ** attempt * 5)
                    continue
                raise LLMError(f"{self.provider} API error {e.code}: {e.read()[:500]!r}") from e
            except urllib.error.URLError as e:
                if attempt < 4:
                    time.sleep(2 ** attempt * 5)
                    continue
                raise LLMError(f"{self.provider}: {e}") from e
        raise LLMError("unreachable")

    def _record(self, model, input_tokens, output_tokens, start: float) -> None:
        self.calls.append({
            "provider": self.provider,
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "seconds": round(time.time() - start, 1),
        })


class AnthropicClient(_HTTPClient):
    provider = "anthropic"

    def __init__(self) -> None:
        super().__init__()
        self.key = os.environ.get("ANTHROPIC_API_KEY")
        self.model = os.environ.get("TASKFACTORY_MODEL")
        if not self.key or not self.model:
            raise LLMError("llm 'anthropic' needs ANTHROPIC_API_KEY and TASKFACTORY_MODEL to be set")
        self.base = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")

    def request(self, system: str, prompt: str, max_tokens: int) -> tuple[str, dict, dict]:
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
        return f"{self.base}/v1/messages", body, headers

    @staticmethod
    def parse(data: dict) -> tuple[str, int | None, int | None, str | None]:
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        usage = data.get("usage", {})
        return text, usage.get("input_tokens"), usage.get("output_tokens"), data.get("model")

    def complete(self, system: str, prompt: str, max_tokens: int = 16000) -> str:
        start = time.time()
        url, body, headers = self.request(system, prompt, max_tokens)
        text, tin, tout, model = self.parse(self._post(url, body, headers))
        self._record(model or self.model, tin, tout, start)
        return text


class GeminiClient(_HTTPClient):
    provider = "gemini"

    def __init__(self) -> None:
        super().__init__()
        self.key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        self.model = os.environ.get("TASKFACTORY_MODEL")
        if not self.key or not self.model:
            raise LLMError("llm 'gemini' needs GEMINI_API_KEY (or GOOGLE_API_KEY) and TASKFACTORY_MODEL to be set")
        self.base = os.environ.get("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com").rstrip("/")

    def request(self, system: str, prompt: str, max_tokens: int) -> tuple[str, dict, dict]:
        model = self.model.removeprefix("models/")
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": max_tokens},
        }
        headers = {"x-goog-api-key": self.key}
        return f"{self.base}/v1beta/models/{model}:generateContent", body, headers

    @staticmethod
    def parse(data: dict) -> tuple[str, int | None, int | None, str | None]:
        candidates = data.get("candidates") or []
        if not candidates:
            reason = (data.get("promptFeedback") or {}).get("blockReason", "no candidates returned")
            raise LLMError(f"gemini returned no answer: {reason}")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        # Thought summaries (thinking models) are not part of the answer.
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text:
            raise LLMError(f"gemini returned an empty answer (finishReason={candidates[0].get('finishReason')})")
        usage = data.get("usageMetadata") or {}
        return text, usage.get("promptTokenCount"), usage.get("candidatesTokenCount"), data.get("modelVersion")

    def complete(self, system: str, prompt: str, max_tokens: int = 16000) -> str:
        start = time.time()
        url, body, headers = self.request(system, prompt, max_tokens)
        text, tin, tout, model = self.parse(self._post(url, body, headers))
        self._record(model or self.model, tin, tout, start)
        return text


BACKENDS = {"anthropic": AnthropicClient, "gemini": GeminiClient}


def make_client(name: str) -> _HTTPClient:
    """Return the live client for ``generation.llm`` (anything but 'replay')."""
    if name not in BACKENDS:
        raise LLMError(f"unknown llm {name!r}; use one of: replay, {', '.join(BACKENDS)}")
    return BACKENDS[name]()


def extract_json(text: str):
    """Parse the first JSON object or array in a model response."""
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    candidate = fence.group(1) if fence else text
    start = min([i for i in (candidate.find("{"), candidate.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise LLMError("no JSON found in model response")
    decoder = json.JSONDecoder()
    obj, _ = decoder.raw_decode(candidate[start:])
    return obj


def extract_tagged(text: str, tag: str) -> str | None:
    """Return the content of <tag>...</tag> in a model response."""
    m = re.search(rf"<{tag}>\n?(.*?)\n?</{tag}>", text, re.S)
    return m.group(1) if m else None
