import json
import subprocess
import sys
from pathlib import Path

import httpx

from bench.mockgw import DEMO_PROFILE, serve
from prreview.backends import GatewayBackend, GatewayError

ROOT = Path(__file__).resolve().parent.parent


def test_mock_gateway_enforces_the_required_headers_like_the_real_one():
    with serve(port=0) as url:
        r = httpx.post(f"{url}/v1/chat/completions", json={"messages": []}, headers={"x-tenant": "t"})
        assert r.status_code == 400 and "x-feature" in r.text
        assert httpx.get(f"{url}/health").json() == {"ok": True, "provider": "mock"}


def test_gateway_backend_talks_to_the_mock_gateway_end_to_end():
    with serve(port=0, profile=DEMO_PROFILE) as url:
        b = GatewayBackend(url, tenant="demo")
        c = b.complete([{"role": "system", "content": "s"}, {"role": "user", "content": "no diff here"}], run_id="pr-001-s1-plain", request_id="pr-001-s1-plain-a0")
        assert json.loads(c.content) == {"findings": []} and c.prompt_tokens > 0
        try:
            GatewayBackend("http://127.0.0.1:9", tenant="t", timeout=0.5).complete([], run_id="r", request_id="q")
        except GatewayError as e:
            assert e.status is None


def test_demo_script_runs_a_bug_pr_and_a_clean_pr_end_to_end():
    p = subprocess.run([sys.executable, "-m", "bench.demo"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-2000:]
    out = p.stdout
    bug, clean = out.split("== PR 2", 1)
    assert "request changes" in bug and "approve" in clean.lower()
    assert "dropped" in bug and ("line_not_in_diff" in bug or "quote_mismatch" in bug) and "mock" in out.lower()
    assert "newly failing" in bug                                   # the demo bug PR breaks an existing test (local trusted repo)
