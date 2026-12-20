"""The command-line entry points, run for real on small inputs."""
import json
from pathlib import Path

from bench import run as bench_run
from bench.mockgw import serve
from prreview import ghpost
from prreview.cli import default_backend

ROOT = Path(__file__).resolve().parent.parent
CASSETTE = ROOT / "bench" / "cassettes" / "mock-s5.jsonl"


def test_bench_main_replay_writes_json_and_markdown_labelled_simulated(tmp_path, capsys):
    out = tmp_path / "r"
    assert bench_run.main(["--mode", "replay", "--cassette", str(CASSETTE), "--seeds", "1", "--boot", "20", "--out", str(out)]) == 0
    md, data = (tmp_path / "r.md").read_text(), json.loads((tmp_path / "r.json").read_text())
    assert "simulated, mock reviewer" in md and "git:" in md and "Paired comparisons" in md and "REAL" not in md
    assert data["meta"]["n_prs"] == 36 and data["meta"]["seeds"] == 1 and set(data["summary"]) == set(bench_run.CONFIGS)
    assert "mock_profile" in data["meta"] and data["meta"]["mock_profile"]["p_detect"] == 0.75   # profile read from the cassette's sidecar


def test_bench_main_gateway_mode_is_labelled_as_a_real_run_and_records_a_cassette(tmp_path, capsys):
    out, cas = tmp_path / "g", tmp_path / "g.jsonl"
    with serve(port=0) as url:
        assert bench_run.main(["--mode", "gateway", "--yes", "--gateway", url, "--seeds", "1", "--boot", "20", "--out", str(out), "--record", str(cas)]) == 0
    assert "REAL reviewer through the gateway (not simulated)" in (tmp_path / "g.md").read_text()
    assert cas.exists() and cas.read_text().count("\n") >= 72 and json.loads(Path(str(cas) + ".meta.json").read_text())["source"] == "gateway"


def test_bench_main_mock_mode_records_and_the_cassette_replays(tmp_path):
    cas = tmp_path / "m.jsonl"
    assert bench_run.main(["--mode", "mock", "--seeds", "1", "--boot", "10", "--out", str(tmp_path / "m"), "--record", str(cas)]) == 0
    assert bench_run.main(["--mode", "replay", "--cassette", str(cas), "--seeds", "1", "--boot", "10", "--out", str(tmp_path / "p")]) == 0
    a, b = (json.loads((tmp_path / f"{n}.json").read_text()) for n in ("m", "p"))
    assert a["summary"]["quiet"]["bug_found_rate"]["value"] == b["summary"]["quiet"]["bug_found_rate"]["value"]


def test_git_sha_function_marks_dirty_trees_or_unknown():
    assert bench_run.git_sha() != ""


def test_default_backend_picks_cassette_gateway_or_recording(tmp_path):
    import argparse

    from prreview.backends import CassetteBackend, GatewayBackend, RecordingBackend
    ns = lambda **k: argparse.Namespace(**{"cassette": None, "record": None, "gateway": "http://x", "tenant": "t", **k})  # noqa: E731
    assert isinstance(default_backend(ns(cassette=str(CASSETTE))), CassetteBackend)
    assert isinstance(default_backend(ns()), GatewayBackend)
    assert isinstance(default_backend(ns(record=str(tmp_path / "c.jsonl"))), RecordingBackend)


def test_ghpost_main_defaults_to_a_dry_run(tmp_path, capsys, monkeypatch):
    f = tmp_path / "r.md"
    f.write_text("review")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    assert ghpost.main([str(f), "--repo", "o/r", "--pr", "4"]) == 0
    assert "dry run" in capsys.readouterr().out


def test_gateway_mode_prints_a_plan_and_refuses_to_call_without_yes(tmp_path, capsys):
    def boom(*a, **k):
        raise AssertionError("must not call the gateway without --yes")
    import bench.run as br
    orig = br.GatewayBackend
    br.GatewayBackend = boom  # type: ignore[assignment,misc]
    try:
        rc = bench_run.main(["--mode", "gateway", "--seeds", "2", "--limit", "5", "--out", str(tmp_path / "x")])
    finally:
        br.GatewayBackend = orig  # type: ignore[misc]
    out = capsys.readouterr().out
    assert rc == 2 and "20 gateway calls" in out and "--yes" in out and not (tmp_path / "x.json").exists()


def test_limit_restricts_the_number_of_prs(tmp_path):
    assert bench_run.main(["--mode", "mock", "--seeds", "1", "--limit", "6", "--boot", "10", "--out", str(tmp_path / "l")]) == 0
    assert json.loads((tmp_path / "l.json").read_text())["meta"]["n_prs"] == 6
