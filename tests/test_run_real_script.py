import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

from bench.mockgw import serve

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "run_real_bench.sh"


def run(args, env_extra=None, tmp=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GATEWAY_", "REAL_"))}
    env["REAL_RESULTS_DIR"] = tempfile.mkdtemp(prefix="real-results-")           # tests never write into docs/results/real
    env.update(env_extra or {})
    return subprocess.run(["bash", str(SCRIPT), *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)


def test_script_is_executable_and_valid_bash():
    assert os.access(SCRIPT, os.X_OK)
    assert subprocess.run(["bash", "-n", str(SCRIPT)]).returncode == 0


def test_it_refuses_without_gateway_settings_and_never_prints_a_key():
    p = run(["--limit", "2", "--seeds", "1", "--yes"])
    assert p.returncode == 2 and "GATEWAY_URL" in p.stderr and "GATEWAY_API_KEY" in p.stderr
    p = run(["--yes"], {"GATEWAY_URL": "http://127.0.0.1:9", "GATEWAY_API_KEY": "super-secret-key-1234"})
    assert "super-secret-key-1234" not in p.stdout + p.stderr


def test_it_refuses_to_call_without_confirmation_when_not_interactive():
    p = run(["--limit", "2", "--seeds", "1"], {"GATEWAY_URL": "http://127.0.0.1:9", "GATEWAY_API_KEY": "k-aaaaaaaaaa"})
    assert p.returncode == 2 and "--yes" in p.stderr + p.stdout and "calls" in p.stdout


def test_bad_arguments_are_rejected():
    for args in (["--limit", "abc"], ["--seeds", "0"], ["--bogus"]):
        assert run(args, {"GATEWAY_URL": "http://x", "GATEWAY_API_KEY": "k-aaaaaaaaaa"}).returncode == 2


def test_mechanics_against_the_local_mock_gateway_write_separate_labelled_results(tmp_path):
    with serve() as url:
        p = run(["--limit", "2", "--seeds", "1", "--yes"], {"GATEWAY_URL": url, "GATEWAY_API_KEY": "k-aaaaaaaaaa", "REAL_RESULTS_DIR": str(tmp_path)})
    assert p.returncode == 0, p.stderr + p.stdout
    mds, jsons = sorted(tmp_path.glob("bench-real-*.md")), sorted(p for p in tmp_path.glob("bench-real-*.json") if "cassette" not in p.name and "recorded" not in p.name)
    assert len(mds) == 1 and len(jsons) == 1
    md = mds[0].read_text()
    assert "REAL reviewer through the gateway (not simulated)" in md and "UNREVIEWED" in md and "docs/RUN-REAL.md" in md
    assert "providers that answered" in md and "mock" in md.split("providers that answered")[1].split("\n")[0]       # a test run shows who really answered
    d = json.loads(jsons[0].read_text())
    assert d["meta"]["n_prs"] == 2 and d["meta"]["mock_profile"] is None and d["meta"]["git_sha"]
    assert "UNREVIEWED" in p.stdout
    rec = sorted(tmp_path.glob("bench-real-*.recorded.json"))
    assert len(rec) == 1
    from prreview.web.recorded import validate
    r = json.loads(rec[0].read_text())
    assert validate(r) is None and r["reviewed"] is False and r["git_sha"] == d["meta"]["git_sha"] and r["date"] == d["meta"]["date"]
    assert len(r["cases"]) == 2 and r["model"].startswith("not stated") and all(c["raw_reply"] for c in r["cases"])
    assert not (ROOT / "docs" / "results" / "real").exists()


def test_the_simulated_results_are_never_written_to(tmp_path):
    before = (ROOT / "docs" / "results" / "bench-mock.json").read_bytes()
    with serve() as url:
        run(["--limit", "1", "--seeds", "1", "--yes"], {"GATEWAY_URL": url, "GATEWAY_API_KEY": "k-aaaaaaaaaa", "REAL_RESULTS_DIR": str(tmp_path)})
    assert (ROOT / "docs" / "results" / "bench-mock.json").read_bytes() == before


@pytest.mark.parametrize("name", ["RUN-REAL.md"])
def test_run_real_doc_covers_cost_how_to_run_and_review_before_quoting(name):
    t = (ROOT / "docs" / name).read_text()
    for needle in ("scripts/run_real_bench.sh --limit 6 --seeds 1", "cost", "GATEWAY_API_KEY", "review", "before you quote", "UNREVIEWED"):
        assert needle in t, needle


def test_dry_run_prints_the_plan_needs_no_settings_and_calls_nothing():
    p = run(["--limit", "6", "--seeds", "1", "--dry-run"])
    assert p.returncode == 0, p.stderr
    out = p.stdout
    assert "nothing was called" in out and "planned requests : 12" in out and "input tokens" in out and "output tokens" in out
    assert "not computed, no prices given" in out                          # no price list in this repo: no invented cost


def test_dry_run_with_prices_shows_a_maximum_and_never_touches_the_network_even_when_a_gateway_is_set():
    p = run(["--limit", "2", "--seeds", "3", "--dry-run", "--price-in", "2", "--price-out", "10"], {"GATEWAY_URL": "http://127.0.0.1:9", "GATEWAY_API_KEY": "super-secret-key-1234"})
    assert p.returncode == 0 and "planned requests : 12" in p.stdout and "maximum cost     : $" in p.stdout
    assert "super-secret-key-1234" not in p.stdout + p.stderr and "127.0.0.1" not in p.stdout + p.stderr


def test_dry_run_writes_no_result_files(tmp_path):
    p = run(["--limit", "2", "--dry-run"], {"REAL_RESULTS_DIR": str(tmp_path / "out")})
    assert p.returncode == 0 and not (tmp_path / "out").exists()


def test_the_plan_numbers_follow_the_arguments():
    from bench.plan import plan
    a, b = plan(2, 1), plan(2, 3)
    assert (a["calls"], a["calls_max"], b["calls"]) == (4, 8, 12) and b["input_tokens_est"] == 3 * a["input_tokens_est"]
    assert a["cost_max_usd"] is None
    c = plan(2, 1, 1.0, 0.0)
    assert abs(c["cost_max_usd"] - c["input_tokens_max"] / 1e6) < 1e-12
    assert plan(None, 1)["prs"] == 36


def test_only_one_price_is_refused():
    from bench.plan import main
    assert main(["--limit", "1", "--price-in", "1"]) == 2
