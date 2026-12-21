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
    mds, jsons = sorted(tmp_path.glob("bench-real-*.md")), sorted(p for p in tmp_path.glob("bench-real-*.json") if "cassette" not in p.name)
    assert len(mds) == 1 and len(jsons) == 1
    md = mds[0].read_text()
    assert "REAL reviewer through the gateway (not simulated)" in md and "UNREVIEWED" in md and "docs/RUN-REAL.md" in md
    assert "providers that answered" in md and "mock" in md.split("providers that answered")[1].split("\n")[0]       # a test run shows who really answered
    d = json.loads(jsons[0].read_text())
    assert d["meta"]["n_prs"] == 2 and d["meta"]["mock_profile"] is None and d["meta"]["git_sha"]
    assert "UNREVIEWED" in p.stdout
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
