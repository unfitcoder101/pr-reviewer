"""The public demo: one FastAPI process. POST /review, GET /health, GET /bench, GET /samples, GET / (one static page).

Every result carries exactly one mode: "simulated" (the rules baseline, the default, or the scripted mock; no model either way),
"recorded" (saved output of a real model; none ships yet) or "live" (through the gateway). Live needs THREE server settings
(REVIEWER_BACKEND=gateway, GATEWAY_URL, GATEWAY_API_KEY) AND the request must carry the owner's bearer token (DEMO_BEARER_TOKEN).
Anything else gets a simulated reviewer. A live label names the provider that answered (x-served-by), never "real model".
Run: python -m prreview.web   (PORT from the environment)."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from bench.mock import ScriptedMockBackend
from bench.mockgw import DEMO_PROFILE
from prreview.backends import Backend, Completion, GatewayBackend
from prreview.diffparse import parse_diff
from prreview.engine import review_diff
from prreview.noise import NoiseConfig
from prreview.rules import RulesBackend

from .config import Settings, load_settings
from .limits import DailyCap, RateLimiter
from .present import present
from .recorded import load_recorded
from .samples import load_samples

ROOT = Path(__file__).resolve().parents[2]
STATIC = Path(__file__).resolve().parent / "static"
log = logging.getLogger("prreview.web")
MOCK_LABEL = "simulated: scripted mock (not a model)"
RULES_LABEL = "simulated: rules baseline (deterministic rules, no model)"
MODES = ("simulated", "recorded", "live")
CSP = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"


class ReviewRequest(BaseModel):
    diff: str | None = None
    sample_id: str | None = None
    title: str = Field("", max_length=300)
    body: str = Field("", max_length=2000)
    mode: Literal["quiet", "verbose"] = "quiet"
    reviewer: Literal["rules", "mock"] = "rules"                 # which simulated reviewer; ignored when a valid owner token asks for the gateway


class RedactFilter(logging.Filter):
    """Last line of defence: if a secret value ever reaches a log message it is replaced before any handler sees it."""

    def __init__(self, secrets_: list[str]) -> None:
        super().__init__()
        self.secrets = [x for x in secrets_ if len(x) >= 8]          # a shorter 'secret' would redact ordinary words

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for s in self.secrets:
            msg = msg.replace(s, "[redacted]")
        record.msg, record.args = msg, None
        return True


class ServedByTap:
    """Wraps a backend and remembers which provider the gateway said answered (x-served-by)."""

    def __init__(self, inner: Backend) -> None:
        self.inner = inner
        self.served_by: str | None = None

    def complete(self, messages: list[dict], *, run_id: str, request_id: str) -> Completion:
        c = self.inner.complete(messages, run_id=run_id, request_id=request_id)
        self.served_by = c.served_by or self.served_by
        return c


def _err(status: int, message: str, **headers: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status, headers=headers)


def create_app(settings: Settings | None = None, *, root: Path | None = None, clock: Callable[[], float] = time.time,
               gateway_transport: httpx.BaseTransport | None = None) -> FastAPI:
    st = settings or load_settings(os.environ)
    root = root or ROOT
    samples, labels = load_samples(root)
    by_id = {s.id: s for s in samples}
    by_diff = {s.diff.strip(): s.pr_id for s in samples if s.pr_id}
    limiter, cap = RateLimiter(st.rate_limit_per_minute, clock), DailyCap(st.daily_cap, clock)
    for f in [f for f in log.filters if isinstance(f, RedactFilter)]:
        log.removeFilter(f)
    log.addFilter(RedactFilter(st.secrets()))
    logging.getLogger("httpx").setLevel(logging.WARNING)                  # httpx logs every request URL at INFO; the gateway URL stays out of logs
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    bench_cache: dict[str, dict] = {}
    recorded, recorded_problems = load_recorded(root / "docs" / "results" / "recorded")
    for problem in recorded_problems:
        log.warning("recorded file skipped: %s", problem)

    app = FastAPI(title="prreview demo", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=st.allowed_origins, allow_methods=["GET", "POST", "OPTIONS"],
                       allow_headers=["authorization", "content-type"], expose_headers=["retry-after"], max_age=600)

    @app.middleware("http")
    async def origin_guard(request: Request, call_next: Callable) -> Response:
        origin = request.headers.get("origin")
        if origin is not None:
            o = origin.rstrip("/")
            same_origin = urlparse(o).netloc == request.headers.get("host", "")
            if o not in st.allowed_origins and not same_origin:
                return _err(403, "this origin is not allowed")
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Callable) -> Response:
        resp: Response = await call_next(request)
        resp.headers.setdefault("x-content-type-options", "nosniff")
        resp.headers.setdefault("referrer-policy", "no-referrer")
        resp.headers.setdefault("content-security-policy", CSP)
        resp.headers.setdefault("cache-control", "no-store")
        return resp

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        log.error("unhandled %s on %s", type(exc).__name__, request.url.path)          # class name only: no message, no traceback values
        return _err(500, "internal error")

    def client_ip(request: Request) -> str:
        if st.trust_proxy:
            fwd = request.headers.get("x-forwarded-for", "")
            if fwd.strip():
                return fwd.split(",")[-1].strip()           # the entry our own proxy appended; earlier ones can be forged by the caller
        return request.client.host if request.client else "unknown"

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "default_reviewer": "rules", "modes": list(MODES), "gateway_available": st.gateway_ready,
                "recorded_runs": len(recorded),
                "limits": {"max_diff_bytes": st.max_diff_bytes, "max_diff_lines": st.max_diff_lines,
                           "rate_limit_per_minute": st.rate_limit_per_minute}}

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html", media_type="text/html")

    @app.get("/samples")
    def list_samples() -> dict:
        return {"samples": [{"id": s.id, "title": s.title} for s in samples]}

    @app.get("/samples/{sample_id}")
    def get_sample(sample_id: str) -> Response:
        s = by_id.get(sample_id)
        return _err(404, "no such sample") if s is None else JSONResponse({"id": s.id, "title": s.title, "diff": s.diff})

    def load_json(rel: str) -> dict | None:
        p = root / rel
        if rel not in bench_cache:
            try:
                bench_cache[rel] = json.loads(p.read_text())
            except (OSError, ValueError):
                return None
        return bench_cache[rel]

    @app.get("/bench")
    def bench() -> Response:
        d = load_json("docs/results/bench-mock.json")
        if d is None:
            return _err(404, "no saved bench results")
        q = load_json("docs/results/quality-mock.json")
        return JSONResponse({"label": d["meta"]["label"], "meta": d["meta"], "summary": d["summary"], "paired": d["paired"], "by_kind": d["by_kind"],
                             "dropped_reasons": d["dropped_reasons"], "quality": q})

    @app.get("/recorded")
    def list_recorded() -> dict:
        return {"runs": [{"id": r.id, "model": r.model, "date": r.date, "git_sha": r.git_sha, "reviewed": r.reviewed, "n_cases": len(r.cases)} for r in recorded.values()],
                "note": "Recorded = saved output of a real model, replayed from a file. None ships with the repo; see docs/RUN-REAL.md."}

    @app.get("/recorded/{run_id}")
    def list_recorded_cases(run_id: str) -> Response:
        run = recorded.get(run_id)
        if run is None:
            return _err(404, "no such recorded run")
        return JSONResponse({"id": run.id, "label": run.label(), "command": run.command, "cases": [{"case_id": k, "title": c["title"]} for k, c in run.cases.items()]})

    @app.get("/recorded/{run_id}/{case_id}")
    def get_recorded(run_id: str, case_id: str) -> Response:
        run = recorded.get(run_id)
        case = run.cases.get(case_id) if run else None
        if run is None or case is None:
            return _err(404, "no such recorded run or case")
        info = {"mode": "recorded", "backend": "recorded", "label": run.label(), "served_by": None, "model": run.model, "reviewed": run.reviewed}
        return JSONResponse({**case["result"], "mode_name": case["result"].get("mode"), "reviewer": info, "title": case["title"], "diff": case["diff"], "raw_reply": case["raw_reply"]})

    def choose_backend(request: Request) -> tuple[Backend | None, dict, Response | None]:
        """(backend, reviewer-info, error). Real model only with the right bearer token AND a fully configured gateway."""
        auth = request.headers.get("authorization")
        if auth is None:
            return None, {}, None
        scheme, _, token = auth.partition(" ")
        if scheme.lower() != "bearer" or not st.bearer_token or not hmac.compare_digest(token.strip().encode(), st.bearer_token.encode()):
            return None, {}, _err(401, "invalid bearer token")
        if not st.gateway_ready:
            return None, {}, _err(503, "gateway mode is not configured on this server")
        gw = GatewayBackend(st.gateway_url, tenant="pr-reviewer", feature="review", timeout=st.gateway_timeout, api_key=st.gateway_api_key,
                            transport=gateway_transport)
        return gw, {"mode": "live", "backend": "gateway", "label": "live, via gateway"}, None

    @app.post("/review")
    async def review(request: Request) -> Response:
        retry = limiter.check(client_ip(request))
        if retry:
            log.info("rate limited")
            return _err(429, f"rate limit: at most {st.rate_limit_per_minute} reviews per minute per client; retry in {retry}s", **{"retry-after": str(retry)})
        if not cap.allow():
            log.info("daily cap reached")
            return _err(429, f"daily cap of {st.daily_cap} reviews reached for this demo; try again tomorrow (UTC)", **{"retry-after": "3600"})
        hard_cap = st.max_diff_bytes * 2 + 8192                     # JSON escaping can double the size of the diff
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > hard_cap:
            return _err(413, f"request too large (limit {st.max_diff_bytes} bytes of diff)")
        chunks, size = [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > hard_cap:
                return _err(413, f"request too large (limit {st.max_diff_bytes} bytes of diff)")
            chunks.append(chunk)
        try:
            payload = json.loads(b"".join(chunks))
            req = ReviewRequest.model_validate(payload)
        except ValueError as e:
            if isinstance(e, ValidationError):
                return JSONResponse({"error": "invalid request", "fields": sorted({".".join(str(p) for p in x["loc"]) for x in e.errors()})}, status_code=422)
            return _err(400, "body is not valid JSON")
        sample = None
        if req.sample_id is not None:
            sample = by_id.get(req.sample_id)
            if sample is None:
                return _err(404, "no such sample")
        diff = sample.diff if sample else req.diff
        if not diff or not diff.strip():
            return _err(422, "send a unified diff in 'diff', or a 'sample_id'")
        n_bytes, n_lines = len(diff.encode()), len(diff.splitlines())
        if n_bytes > st.max_diff_bytes:
            return _err(413, f"diff is {n_bytes} bytes; the limit is {st.max_diff_bytes}")
        if n_lines > st.max_diff_lines:
            return _err(413, f"diff has {n_lines} lines; the limit is {st.max_diff_lines} lines")
        if not parse_diff(diff):
            return _err(422, "that does not look like a unified diff (expected 'diff --git' or '---/+++' headers and @@ hunks)")
        backend, info, err = choose_backend(request)
        if err is not None:
            return err
        run_id = "pr-999-s1-plain"
        if backend is None and req.reviewer == "rules":
            backend = RulesBackend()
            info = {"mode": "simulated", "backend": "rules", "label": RULES_LABEL, "served_by": "rules"}
        elif backend is None:
            pr_id = (sample.pr_id if sample else by_diff.get(diff.strip()))
            run_id = f"{pr_id}-s1-plain" if pr_id else run_id
            backend = ScriptedMockBackend(labels, DEMO_PROFILE)
            info = {"mode": "simulated", "backend": "mock", "label": MOCK_LABEL, "served_by": "mock"}
        tap = ServedByTap(backend)
        cfg = NoiseConfig.quiet() if req.mode == "quiet" else NoiseConfig.verbose()
        rid = secrets.token_hex(4)
        t0 = time.perf_counter()
        try:
            result = await run_in_threadpool(review_diff, diff, backend=tap, title=req.title, body=req.body, noise=cfg, run_id=run_id)
        finally:
            if isinstance(backend, GatewayBackend):
                backend.close()                      # one HTTP client per request: close it, or sockets pile up
        ms = int((time.perf_counter() - t0) * 1000)
        if info["backend"] == "gateway":
            served = tap.served_by or "unknown"
            info = {**info, "served_by": served, "label": f"live, via gateway, provider: {served}"}
        hide = [st.gateway_url, st.gateway_api_key, st.bearer_token]
        body = present(result, reviewer=info, hide=hide)
        body.update(request_id=rid, elapsed_ms=ms)
        log.info("review id=%s backend=%s verdict=%s findings=%d dropped=%d bytes=%d ms=%d client=%s", rid, info["backend"], result.verdict,
                 len(result.findings), len(result.dropped), n_bytes, ms, hashlib.sha256(client_ip(request).encode()).hexdigest()[:8])
        return JSONResponse(body, status_code=502 if result.verdict is None else 200)

    return app


def main() -> None:
    import uvicorn
    st = load_settings(os.environ)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    uvicorn.run(create_app(st), host="0.0.0.0", port=st.port, log_level="warning", proxy_headers=False)


if __name__ == "__main__":
    main()
