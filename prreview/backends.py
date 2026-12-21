"""Where model replies come from: the gateway over HTTP, or a cassette (recorded replies, no network).

The reviewer only knows the tiny `Backend` protocol, so tests, the bench, CI replay and real runs differ in
ONE object. Nothing here ever talks to a model provider directly: only to the gateway you point it at.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx


@dataclass(frozen=True)
class Completion:
    content: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    served_by: str | None = None      # the gateway's x-served-by header: which provider answered


class Backend(Protocol):
    def complete(self, messages: list[dict], *, run_id: str, request_id: str) -> Completion: ...


class GatewayError(Exception):
    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class GatewayBackend:
    """POST {base_url}/v1/chat/completions with the headers the gateway requires.

    `x-expect: json` asks the gateway to treat an HTTP-200 reply that is not JSON as a failure and fail over.
    The API key (if the gateway needs one) is read from the GATEWAY_API_KEY environment variable only."""

    def __init__(self, base_url: str = "http://localhost:8000", *, tenant: str = "pr-review-bot", feature: str = "pr-review",
                 timeout: float = 60.0, max_tokens: int = 1200, model: str | None = None, api_key: str | None = None,
                 transport: httpx.BaseTransport | None = None) -> None:
        self.base_url, self.tenant, self.feature = base_url.rstrip("/"), tenant, feature
        self.max_tokens, self.model, self._api_key = max_tokens, model, api_key
        self._client = httpx.Client(timeout=timeout, transport=transport)

    def close(self) -> None:
        self._client.close()

    def complete(self, messages: list[dict], *, run_id: str, request_id: str) -> Completion:
        headers = {"x-tenant": self.tenant, "x-feature": self.feature, "x-run-id": run_id, "x-request-id": request_id,
                   "x-expect": "json", "content-type": "application/json"}
        key = self._api_key or os.environ.get("GATEWAY_API_KEY")
        if key:
            headers["authorization"] = f"Bearer {key}"
        body: dict = {"messages": messages, "temperature": 0, "max_tokens": self.max_tokens}
        if self.model:
            body["model"] = self.model
        try:
            r = self._client.post(f"{self.base_url}/v1/chat/completions", headers=headers, json=body)
        except httpx.HTTPError as e:
            raise GatewayError(f"cannot reach the gateway at {self.base_url}: {e.__class__.__name__}") from e
        if r.status_code != 200:
            raise GatewayError(f"gateway returned HTTP {r.status_code}", status=r.status_code)
        try:
            data = r.json()
            usage = data.get("usage") or {}
            return Completion(data["choices"][0]["message"]["content"], int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)),
                              served_by=(r.headers.get("x-served-by") or "")[:64] or None)
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise GatewayError("gateway reply is not an OpenAI-style chat completion") from e


class CassetteMiss(Exception):
    pass


def _key(messages: list[dict], run_id: str) -> str:
    blob = json.dumps({"run": run_id, "messages": messages}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


class CassetteBackend:
    """Replay recorded replies. A request that differs in any way (prompt, run id) is a miss on purpose:
    a prompt change must be re-recorded and re-measured, not silently reuse old answers."""

    def __init__(self, path: str | Path) -> None:
        self._entries: dict[str, dict] = {}
        for line in Path(path).read_text().splitlines():
            if line.strip():
                e = json.loads(line)
                self._entries[e["key"]] = e

    def complete(self, messages: list[dict], *, run_id: str, request_id: str) -> Completion:
        e = self._entries.get(_key(messages, run_id))
        if e is None:
            raise CassetteMiss(f"no recorded reply for run {run_id!r} with this prompt; the prompt changed, so re-record the cassette")
        return Completion(e["content"], e["prompt_tokens"], e["completion_tokens"])


class RecordingBackend:
    """Wrap a backend and append every reply to a cassette file."""

    def __init__(self, inner: Backend, path: str | Path) -> None:
        self.inner, self.path = inner, Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def complete(self, messages: list[dict], *, run_id: str, request_id: str) -> Completion:
        c = self.inner.complete(messages, run_id=run_id, request_id=request_id)
        entry = {"key": _key(messages, run_id), "run_id": run_id, "content": c.content,
                 "prompt_tokens": c.prompt_tokens, "completion_tokens": c.completion_tokens}
        with self.path.open("a") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return c
