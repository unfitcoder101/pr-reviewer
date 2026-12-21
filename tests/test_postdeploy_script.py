import contextlib
import re
import socket
import subprocess
import threading
import time
from pathlib import Path

import uvicorn

from prreview.web.app import create_app
from prreview.web.config import Settings

ROOT = Path(__file__).resolve().parent.parent


@contextlib.contextmanager
def live(**kw):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    base = dict(max_diff_bytes=20_000, max_diff_lines=500, rate_limit_per_minute=8, daily_cap=10_000)
    base.update(kw)
    server = uvicorn.Server(uvicorn.Config(create_app(Settings(**base)), host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        t.join(5)


def run_post(url, env=None):
    import os
    return subprocess.run(["bash", "scripts/postdeploy_check.sh", url], cwd=ROOT, capture_output=True, text=True, timeout=180, env={**os.environ, **(env or {})})


def test_all_checks_pass_against_the_local_mock_demo():
    with live() as url:
        p = run_post(url)
    assert p.returncode == 0, p.stdout + p.stderr
    for check in ("health", "page", "sample review returns findings", "oversize diff refused", "wrong origin refused", "no secret-looking strings", "rate limit returns 429"):
        assert re.search(rf"PASS\s+{re.escape(check)}", p.stdout), (check, p.stdout)
    assert "FAIL" not in p.stdout


def test_a_server_without_a_rate_limit_that_triggers_is_reported_as_fail():
    with live(rate_limit_per_minute=100_000) as url:
        p = run_post(url)
    assert p.returncode == 1 and re.search(r"FAIL\s+rate limit returns 429", p.stdout)
    assert re.search(r"PASS\s+health", p.stdout)


def test_an_unreachable_url_fails_health_without_hanging():
    p = run_post("http://127.0.0.1:9", {"POSTDEPLOY_HEALTH_WAIT": "2"})
    assert p.returncode == 1 and re.search(r"FAIL\s+health", p.stdout)


def test_usage_error_without_a_url():
    p = subprocess.run(["bash", "scripts/postdeploy_check.sh"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 2 and "usage" in (p.stdout + p.stderr).lower()
