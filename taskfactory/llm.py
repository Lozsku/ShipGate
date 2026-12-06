"""Model access.

Two backends behind one interface:

* ``anthropic``: calls the Anthropic Messages API over HTTPS with only the
  standard library. Needs ANTHROPIC_API_KEY and TASKFACTORY_MODEL (the model id
  to use). ANTHROPIC_BASE_URL is honoured if set.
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


class AnthropicClient:
    def __init__(self) -> None:
        self.key = os.environ.get("ANTHROPIC_API_KEY")
        self.model = os.environ.get("TASKFACTORY_MODEL")
        if not self.key or not self.model:
            raise LLMError("live mode needs ANTHROPIC_API_KEY and TASKFACTORY_MODEL to be set")
        self.base = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
        self.calls: list[dict] = []

    def complete(self, system: str, prompt: str, max_tokens: int = 16000) -> str:
        body = json.dumps({
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }).encode()
        req = urllib.request.Request(
            f"{self.base}/v1/messages",
            data=body,
            headers={
                "content-type": "application/json",
                "x-api-key": self.key,
                "anthropic-version": "2023-06-01",
            },
        )
        for attempt in range(5):
            try:
                start = time.time()
                with urllib.request.urlopen(req, timeout=600) as resp:
                    data = json.loads(resp.read())
                text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
                self.calls.append({
                    "model": data.get("model", self.model),
                    "input_tokens": data.get("usage", {}).get("input_tokens"),
                    "output_tokens": data.get("usage", {}).get("output_tokens"),
                    "seconds": round(time.time() - start, 1),
                })
                return text
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 529) and attempt < 4:
                    time.sleep(2 ** attempt * 5)
                    continue
                raise LLMError(f"API error {e.code}: {e.read()[:500]!r}") from e
            except urllib.error.URLError as e:
                if attempt < 4:
                    time.sleep(2 ** attempt * 5)
                    continue
                raise LLMError(str(e)) from e
        raise LLMError("unreachable")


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
