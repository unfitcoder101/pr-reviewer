import subprocess
import sys
from pathlib import Path

import httpx
import yaml

from prreview import ghpost
from scripts import secret_scan

ROOT = Path(__file__).resolve().parent.parent


def test_posting_is_a_dry_run_by_default_and_makes_no_request():
    def boom(req):
        raise AssertionError("no network in a dry run")
    out = ghpost.post_review("hello", repo="o/r", pr_number=3, token="t", transport=httpx.MockTransport(boom))
    assert "dry run" in out.lower()


def test_without_a_token_it_never_posts_even_when_asked():
    def boom(req):
        raise AssertionError("no token, no request")
    assert "dry run" in ghpost.post_review("x", repo="o/r", pr_number=3, token=None, dry_run=False, transport=httpx.MockTransport(boom)).lower()


def test_real_post_goes_to_the_issue_comments_endpoint_with_a_bearer_token_and_truncates():
    seen = {}

    def handler(req):
        seen.update(url=str(req.url), auth=req.headers["authorization"], body=req.read())
        return httpx.Response(201, json={"html_url": "https://github.com/o/r/pull/3#c1"})
    out = ghpost.post_review("x" * 100_000, repo="o/r", pr_number=3, token="tok", dry_run=False, transport=httpx.MockTransport(handler))
    assert seen["url"] == "https://api.github.com/repos/o/r/issues/3/comments" and seen["auth"] == "Bearer tok"
    assert len(seen["body"]) < 70_000 and "posted" in out.lower()


def test_post_failure_is_reported_not_raised():
    out = ghpost.post_review("x", repo="o/r", pr_number=3, token="tok", dry_run=False, transport=httpx.MockTransport(lambda r: httpx.Response(403, json={})))
    assert "failed" in out.lower() and "403" in out


def test_repo_and_pr_arguments_are_validated_before_building_a_url():
    for bad in ("../x", "a/b/c", "a b/c", ""):
        assert "invalid" in ghpost.post_review("x", repo=bad, pr_number=1, token="t", dry_run=False, transport=httpx.MockTransport(lambda r: httpx.Response(201, json={}))).lower()


def load(name):
    return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text())


def test_review_workflow_is_safe_by_default():
    wf = load("pr-review.yml")
    on = wf.get("on") or wf.get(True)
    assert "pull_request" in on and "pull_request_target" not in on          # forks never get secrets or write tokens
    assert wf["permissions"] == {"contents": "read"}                         # dry run needs no write access
    steps = [s for job in wf["jobs"].values() for s in job["steps"]]
    for s in steps:
        assert "${{" not in s.get("run", ""), s                              # untrusted values (branch names) only via env
    assert "--run-tests" not in " ".join(s.get("run", "") for s in steps)                                         # never execute PR code in the workflow


def test_ci_workflow_runs_the_quality_gates_including_the_replay_gate():
    wf = load("ci.yml")
    runs = " ".join(s.get("run", "") for job in wf["jobs"].values() for s in job["steps"])
    for needle in ("ruff check", "mypy", "pytest", "--fail-under", "secret_scan", "bench.gate"):
        assert needle in runs, needle
    assert "bench.run" not in runs.replace("bench.gate", "") or "--mode replay" in runs     # CI never calls a model


# ---- secret scan -------------------------------------------------------------------------------

def test_scanner_finds_real_looking_secrets_and_ignores_allowlisted_paths(tmp_path):
    bad = tmp_path / "a.py"
    bad.write_text('KEY = "AKIA' + "ABCDEFGHIJKLMNOP" + '"\n-----BEGIN ' + 'PRIVATE KEY-----\napi_key = "' + "x9f8e7d6c5b4a3" + 'zzzz1111"\n')
    found = secret_scan.scan_file(bad, "a.py")
    assert len(found) == 3
    assert secret_scan.scan_file(bad, "bench/data/prs.json") == []             # the bench's fake secrets live here on purpose


def test_scanner_is_clean_on_this_repository():
    p = subprocess.run([sys.executable, "scripts/secret_scan.py"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0, p.stdout


def test_env_files_are_never_tracked():
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert not [t for t in tracked if t.rsplit("/", 1)[-1].startswith(".env") and not t.endswith(".example")]


def test_ci_gate_passes_explicit_thresholds_for_precision_and_recall():
    runs = " ".join(s.get("run", "") for job in load("ci.yml")["jobs"].values() for s in job["steps"])
    assert "bench.gate --max-drop 0.03 --max-category-drop 0.15" in runs
