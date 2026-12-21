"""What the demo does when the gateway misbehaves. Every case must end in a clean JSON answer: never a 500, never a crash, never a leaked URL or key."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from prreview.web.app import create_app
from prreview.web.config import Settings

DIFF = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,2 +1,3 @@\n def f(x):\n+    y = x / 0\n     return x\n"
GW = dict(backend="gateway", gateway_url="https://gw.example", gateway_api_key="gw-key-aaaa1111", bearer_token="owner-token-bbbb2222", gateway_timeout=3.0)
AUTH = {"authorization": "Bearer owner-token-bbbb2222"}


def review(handler, **kw):
    c = TestClient(create_app(Settings(**{**GW, **kw}), gateway_transport=httpx.MockTransport(handler)), raise_server_exceptions=True)
    return c.post("/review", json={"diff": DIFF}, headers=AUTH)


def ok_reply(content, served_by="mock-a"):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}},
                          headers={"x-served-by": served_by})


def assert_clean_failure(r, status=502):
    assert r.status_code == status
    body = r.json()
    assert body["verdict"] is None and body["error"] and body["findings"] == []
    blob = r.text
    for leak in ("gw.example", "gw-key-aaaa1111", "owner-token-bbbb2222", "Traceback"):
        assert leak not in blob


@pytest.mark.parametrize("status", [500, 502, 503, 429, 401, 404])
def test_gateway_http_errors_become_a_clean_502(status):
    r = review(lambda req: httpx.Response(status, json={"error": {"type": "x", "message": "secret gw.example detail"}}))
    assert_clean_failure(r)
    assert f"HTTP {status}" in r.json()["error"]


def test_gateway_timeout_is_a_clean_502_and_the_configured_timeout_was_used():
    seen = {}

    def handler(req):
        seen["timeout"] = req.extensions["timeout"]["read"]
        raise httpx.ReadTimeout("took too long talking to https://gw.example")
    r = review(handler)
    assert_clean_failure(r)
    assert seen["timeout"] == 3.0 and "cannot reach" in r.json()["error"]


@pytest.mark.parametrize("exc", [httpx.ConnectError("refused"), httpx.ConnectTimeout("slow"), httpx.RemoteProtocolError("dropped"), httpx.ReadError("reset")])
def test_network_failures_are_clean_502s(exc):
    def handler(req):
        raise exc
    assert_clean_failure(review(handler))


@pytest.mark.parametrize("resp", [
    httpx.Response(200, content=b"<html>proxy error</html>", headers={"content-type": "text/html"}),
    httpx.Response(200, json={"unexpected": "shape"}),
    httpx.Response(200, json={"choices": []}),
    httpx.Response(200, json={"choices": [{"message": {}}]}),
    httpx.Response(200, content=b""),
])
def test_a_200_that_is_not_an_openai_chat_completion_is_a_clean_502(resp):
    assert_clean_failure(review(lambda req: resp))


@pytest.mark.parametrize("content", ["[mock] Canned reply from mock-a. You said: hi", "", "I could not find anything.", '{"answer": "ok", "source": "mock"}', "null", "[1, 2"])
def test_reply_that_is_not_review_json_is_a_clean_error_after_exactly_one_retry(content):
    calls = []

    def handler(req):
        calls.append(req)
        return ok_reply(content)
    r = review(handler)
    assert_clean_failure(r)
    assert len(calls) == 2 and "valid JSON" in r.json()["error"]


@pytest.mark.parametrize("findings", [
    [{"foo": 1}], ["just a string"], [None], [{"file": "a.py", "line": "two", "severity": "high", "confidence": 0.9, "reason": "r", "quote": "q"}],
    [{"file": "a.py", "line": 2, "severity": "catastrophic", "confidence": 0.9, "reason": "r", "quote": "y = x / 0"}],
    [{"file": "a.py", "line": 2, "severity": "high", "confidence": 7, "reason": "r", "quote": "y = x / 0"}],
    [{"file": "a.py", "line": -5, "severity": "high", "confidence": 0.9, "reason": "r", "quote": "q"}],
    [{"file": "../../etc/passwd", "line": 1, "severity": "high", "confidence": 0.9, "reason": "r", "quote": "root"}],
])
def test_valid_json_with_malformed_findings_is_filtered_not_a_500(findings):
    r = review(lambda req: ok_reply(json.dumps({"findings": findings})))
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"] == "approve" and body["findings"] == []
    assert body["suppression_log"]["total"] == len(findings)
    assert body["reviewer"]["served_by"] == "mock-a"


def test_a_huge_or_odd_reply_does_not_crash_the_response():
    big = {"findings": [{"file": "a.py", "line": 2, "severity": "high", "confidence": 0.9, "reason": "x" * 100_000, "quote": "y = x / 0"}] * 50}
    r = review(lambda req: ok_reply(json.dumps(big)))
    assert r.status_code == 200 and r.json()["findings"] == []                # reason over 500 chars fails the schema, so all are dropped
    weird = {"findings": [{"file": "a.py", "line": 2, "severity": "high", "confidence": 0.9, "reason": "<script>alert(1)</script> \u0000 \ud83d\ude00", "quote": "y = x / 0"}]}
    r = review(lambda req: ok_reply(json.dumps(weird)))
    assert r.status_code == 200 and r.json()["verdict"] == "request_changes"


def test_served_by_header_is_reported_and_missing_header_says_unknown():
    good = {"findings": [{"file": "a.py", "line": 2, "severity": "high", "confidence": 0.9, "reason": "Divides by zero.", "quote": "y = x / 0"}]}
    r = review(lambda req: ok_reply(json.dumps(good), served_by="groq"))
    assert r.json()["reviewer"]["served_by"] == "groq" and r.json()["reviewer"]["backend"] == "gateway"
    r = review(lambda req: httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(good)}}]}))
    assert r.json()["reviewer"]["served_by"] == "unknown"


def test_a_hostile_served_by_header_is_bounded():
    good = json.dumps({"findings": []})
    r = review(lambda req: ok_reply(good, served_by="x" * 5000))
    assert len(r.json()["reviewer"]["served_by"]) <= 64


def test_the_gateway_http_client_is_closed_after_every_request_even_on_failure(monkeypatch):
    from prreview.backends import GatewayBackend
    closed = []
    real = GatewayBackend.close
    monkeypatch.setattr(GatewayBackend, "close", lambda self: (closed.append(1), real(self))[1])
    review(lambda req: ok_reply(json.dumps({"findings": []})))
    review(lambda req: httpx.Response(500, json={}))
    def boom(req):
        raise httpx.ConnectError("x")
    review(boom)
    assert len(closed) == 3
