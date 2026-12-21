"""Contract tests against the REAL llm-gateway code running locally with MOCK providers only (mock-a, mock-b). Opt-in:

    RUN_LIVE_GATEWAY=1 .venv/bin/pytest tests/test_gateway_live.py -v        # needs ~/dev/llm-gateway (or GATEWAY_REPO) with its .venv

The gateway is started as a subprocess on a free local port and stopped afterwards; its repo is not modified. Provider keys, chaos and admin tokens are forced
empty/throwaway in the subprocess environment, so nothing from any .env can reach a real provider. The gateway key is generated here and never printed.
"""
import contextlib
import json
import os
import secrets
import socket
import subprocess
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from prreview.backends import GatewayBackend
from prreview.web.app import create_app
from prreview.web.config import Settings

REPO = Path(os.environ.get("GATEWAY_REPO", Path.home() / "dev" / "llm-gateway"))
pytestmark = pytest.mark.skipif(os.environ.get("RUN_LIVE_GATEWAY") != "1" or not (REPO / ".venv" / "bin" / "uvicorn").exists(),
                                reason="opt-in: set RUN_LIVE_GATEWAY=1 and have the gateway repo with its .venv")

DIFF = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,2 +1,3 @@\n def f(x):\n+    y = x / 0\n     return x\n"
OWNER = "owner-token-for-this-test"


@pytest.fixture(scope="module")
def gw():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    key, admin = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    env = {k: v for k, v in os.environ.items() if not k.endswith(("_API_KEY", "_TOKEN", "_KEYS"))}
    env.update(GROQ_API_KEY="", GEMINI_API_KEY="", GATEWAY_API_KEY=key, CHAOS_TOKEN="", ADMIN_TOKEN=admin, TENANT_KEYS="", PROVIDER_ORDER="mock-a,mock-b",
               TRACE_DB=":memory:", REDIS_URL="", DEMO_USE_REAL_PROVIDERS="false", RATE_LIMIT_PER_MIN="100000", DAILY_CAP="1000000", MAX_INPUT_CHARS="200000")
    proc = subprocess.Popen([str(REPO / ".venv" / "bin" / "uvicorn"), "main:create_app", "--factory", "--port", str(port), "--log-level", "warning"],
                            cwd=REPO, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            with contextlib.suppress(httpx.HTTPError):
                if httpx.get(f"{url}/ready", timeout=1).status_code == 200:
                    break
            time.sleep(0.2)
        else:
            pytest.fail("the gateway did not become ready")
        providers = [p["name"] for p in httpx.get(f"{url}/status").json()["providers"]]
        assert providers == ["mock-a", "mock-b"], providers                      # mocks only, or this test refuses to go on
        yield {"url": url, "key": key, "admin": admin}
    finally:
        proc.terminate()
        proc.wait(10)


def chaos(gw, mode):
    for p in ("mock-a", "mock-b"):
        assert httpx.post(f"{gw['url']}/chaos/{p}", params={"mode": mode}).status_code == 200


@pytest.fixture(autouse=True)
def reset_chaos(gw):
    chaos(gw, "ok")
    yield
    chaos(gw, "ok")


def app_client(gw, **kw):
    st = Settings(backend="gateway", gateway_url=gw["url"], gateway_api_key=gw["key"], bearer_token=OWNER, **kw)
    return TestClient(create_app(st))


def review(c):
    return c.post("/review", json={"diff": DIFF}, headers={"authorization": f"Bearer {OWNER}"})


def test_tenant_and_feature_headers_arrive_at_the_gateway(gw):
    r = review(app_client(gw))
    rid = "pr-999-s1-plain-a0"
    t = httpx.get(f"{gw['url']}/trace/{rid}", headers={"authorization": f"Bearer {gw['admin']}"})
    assert t.status_code == 200, (r.status_code, t.text[:200])
    text = json.dumps(t.json())
    assert '"pr-reviewer"' in text and '"review"' in text, text[:400]


def test_x_served_by_is_returned_by_the_gateway_and_read_by_the_client(gw):
    b = GatewayBackend(gw["url"], tenant="pr-reviewer", feature="review", api_key=gw["key"], timeout=10)
    c = b.complete([{"role": "system", "content": "[mock:json]"}, {"role": "user", "content": "hi"}], run_id="live-1", request_id="live-served-by-1")
    assert c.served_by in ("mock-a", "mock-b") and json.loads(c.content)["source"] == "mock"
    b.close()


def test_mock_replies_that_are_not_review_json_give_a_clean_502_from_the_demo(gw):
    r = review(app_client(gw))
    assert r.status_code == 502 and r.json()["verdict"] is None
    assert "HTTP 502" in r.json()["error"] and gw["url"] not in r.text and gw["key"] not in r.text


def test_all_providers_failing_gives_a_clean_error_not_a_crash(gw):
    chaos(gw, "fail")
    r = review(app_client(gw))
    assert r.status_code == 502 and r.json()["verdict"] is None and r.json()["error"]
    assert gw["key"] not in r.text


def test_a_slow_gateway_hits_the_demo_timeout_and_gives_a_clean_error(gw):
    chaos(gw, "slow")
    t0 = time.time()
    r = review(app_client(gw, gateway_timeout=0.5))
    assert r.status_code == 502 and "cannot reach the gateway" in r.json()["error"] and gw["url"] not in r.text
    assert time.time() - t0 < 10                                                         # two attempts at most, each bounded by the timeout


def test_garbled_provider_output_is_handled_without_a_500(gw):
    chaos(gw, "garble")
    r = review(app_client(gw))
    assert r.status_code == 502 and r.json()["verdict"] is None


def chat_requests_seen(gw):
    text = httpx.get(f"{gw['url']}/metrics").text
    return sum(float(ln.rsplit(" ", 1)[1]) for ln in text.splitlines() if ln.startswith("gateway_requests_total{"))


def test_public_requests_still_never_reach_the_gateway(gw):
    c = app_client(gw)
    before = chat_requests_seen(gw)
    for _ in range(3):
        r = c.post("/review", json={"diff": DIFF})
        assert r.status_code == 200 and r.json()["reviewer"]["backend"] == "mock"
    assert chat_requests_seen(gw) == before
    review(c)                                                                            # control: the owner's request does reach it
    assert chat_requests_seen(gw) > before
