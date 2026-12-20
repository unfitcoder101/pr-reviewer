"""A tiny stand-in for the LLM gateway, for demos and tests: OpenAI-style POST /v1/chat/completions, answers come from the
scripted MOCK reviewer. It insists on the same headers the real gateway insists on (x-tenant, x-feature, x-request-id),
so a client that forgets them fails here too. Python standard library only.

    python -m bench.mockgw --port 8765 [--profile demo]
"""
from __future__ import annotations

import argparse
import contextlib
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bench.mock import MockProfile, ScriptedMockBackend

DATA = Path(__file__).resolve().parent / "data"
# For the demo: always finds the seeded bug, but also invents a finding, repeats itself and nitpicks, so the noise control has work to do.
DEMO_PROFILE = MockProfile(p_detect=1.0, p_detect_with_failing_tests=1.0, p_medium_detect=0.0, p_misnumber=0.0, p_hallucination=1.0,
                           p_nitpick=1.0, p_false_high=0.0, p_duplicate=1.0, p_bad_json=0.0)
REQUIRED = ("x-tenant", "x-feature", "x-request-id")


def make_handler(backend: ScriptedMockBackend) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("content-type", "application/json")
            self.send_header("x-served-by", "mock")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self._send(200, {"ok": True, "provider": "mock"})
            else:
                self._send(404, {"error": {"type": "not_found"}})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/v1/chat/completions":
                return self._send(404, {"error": {"type": "not_found"}})
            missing = [h for h in REQUIRED if not self.headers.get(h)]
            if missing:
                return self._send(400, {"error": {"type": "missing_header", "message": "missing required header(s): " + ", ".join(missing)}})
            body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
            c = backend.complete(body.get("messages", []), run_id=self.headers.get("x-run-id", "pr-000-s0-plain"), request_id=self.headers["x-request-id"])
            self._send(200, {"choices": [{"message": {"role": "assistant", "content": c.content}}],
                             "usage": {"prompt_tokens": c.prompt_tokens, "completion_tokens": c.completion_tokens}})

        def log_message(self, *args: object) -> None:
            pass

    return Handler


@contextlib.contextmanager
def serve(port: int = 0, profile: MockProfile | None = None, data: Path = DATA) -> Iterator[str]:
    labels = json.loads((data / "labels.json").read_text())
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(ScriptedMockBackend(labels, profile or MockProfile())))
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--profile", choices=["default", "demo"], default="default")
    a = ap.parse_args()
    with serve(a.port, DEMO_PROFILE if a.profile == "demo" else None) as url:
        print(f"mock gateway on {url} (answers are scripted, not a model). Ctrl-C to stop.")
        threading.Event().wait()


if __name__ == "__main__":
    main()
