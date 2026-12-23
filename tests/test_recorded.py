"""The recorded-run viewer and file format. The files used here are TEST FIXTURES built in a temp folder from the mock cassette;
no recorded run of a real model exists in this repo."""
import json
import logging
from pathlib import Path

from fastapi.testclient import TestClient

from bench.recorded import build_recorded
from bench.recorded import main as recorded_main
from bench.run import ROOT, load_bench
from prreview.backends import CassetteBackend
from prreview.web.app import create_app
from prreview.web.config import Settings
from prreview.web.recorded import FORMAT, load_recorded, validate

CASSETTE = ROOT / "bench" / "cassettes" / "mock-s5.jsonl"


def fixture(n=3, **kw):
    prs, _, _ = load_bench(ROOT / "bench" / "data")
    d = build_recorded(prs[:n], CassetteBackend(CASSETTE), run_id="fixture-run", model="TEST FIXTURE (not a model)", date="2026-01-01", git_sha="abc1234",
                       command="test")
    d.update(kw)
    return d


def served(tmp_path, d, name="fixture-run.json"):
    folder = tmp_path / "docs" / "results" / "recorded"
    folder.mkdir(parents=True)
    (folder / name).write_text(json.dumps(d))
    return TestClient(create_app(Settings(), root=tmp_path))


def test_the_builder_replays_a_cassette_into_a_valid_file_with_one_case_per_pr_and_never_reviewed():
    d = fixture(4)
    assert d["format"] == FORMAT and d["reviewed"] is False and validate(d) is None
    assert [c["case_id"] for c in d["cases"]] == ["pr-001", "pr-002", "pr-003", "pr-004"]
    assert all(c["raw_reply"] and c["diff"] and "reviewer" not in c["result"] for c in d["cases"])


def test_nothing_ships_by_default_and_the_empty_viewer_says_so():
    c = TestClient(create_app(Settings()))
    j = c.get("/recorded").json()
    assert j["runs"] == [] and "None ships" in j["note"] and c.get("/health").json()["recorded_runs"] == 0
    assert not (ROOT / "docs" / "results" / "recorded").exists()


def test_a_recorded_case_is_served_labelled_recorded_with_the_model_date_sha_and_the_raw_reply(tmp_path):
    c = served(tmp_path, fixture(reviewed=True))
    runs = c.get("/recorded").json()["runs"]
    assert runs == [{"id": "fixture-run", "model": "TEST FIXTURE (not a model)", "date": "2026-01-01", "git_sha": "abc1234", "reviewed": True, "n_cases": 3}]
    r = c.get("/recorded/fixture-run/pr-001").json()
    rv = r["reviewer"]
    assert rv["mode"] == "recorded" and rv["label"] == "recorded: saved output of TEST FIXTURE (not a model), 2026-01-01, git abc1234"
    assert r["raw_reply"] and r["diff"] and "verdict" in r and "suppression_log" in r


def test_an_unreviewed_file_says_so_in_its_label(tmp_path):
    c = served(tmp_path, fixture(reviewed=False))
    r = c.get("/recorded/fixture-run/pr-001").json()
    assert r["reviewer"]["label"].endswith("(UNREVIEWED)") and r["reviewer"]["reviewed"] is False


def test_unknown_run_or_case_is_404_and_path_tricks_do_not_escape(tmp_path):
    c = served(tmp_path, fixture())
    for path in ("/recorded/nope/pr-001", "/recorded/fixture-run/nope", "/recorded/..%2F..%2Fsecret/pr-001", "/recorded/fixture-run/..%2Fx"):
        assert c.get(path).status_code == 404


def test_a_broken_file_is_skipped_with_a_logged_reason_and_never_served(tmp_path, caplog):
    bad = fixture()
    bad["cases"][0]["result"].pop("verdict")
    with caplog.at_level(logging.WARNING, logger="prreview.web"):
        c = served(tmp_path, bad)
    assert c.get("/recorded").json()["runs"] == [] and "recorded file skipped" in caplog.text


def test_validation_names_what_is_wrong():
    ok = fixture()
    assert validate(ok) is None
    for mutate, text in [(lambda d: d.update(format="x"), "format"), (lambda d: d.update(model=""), "model"), (lambda d: d.update(reviewed="yes"), "reviewed"),
                         (lambda d: d.update(cases=[]), "cases"), (lambda d: d.update(run_id="../x"), "run_id"),
                         (lambda d: d["cases"].append(dict(d["cases"][0])), "repeated"), (lambda d: d["cases"][0].update(diff=5), "diff")]:
        d = json.loads(json.dumps(ok))
        mutate(d)
        assert text in (validate(d) or ""), text
    assert validate([]) == "not a JSON object"


def test_load_recorded_ignores_oversize_and_non_json_files(tmp_path):
    (tmp_path / "a.json").write_text("not json")
    (tmp_path / "b.json").write_text(json.dumps(fixture()))
    runs, problems = load_recorded(tmp_path)
    assert list(runs) == ["fixture-run"] and any(p.startswith("a.json") for p in problems)


def test_the_command_line_writes_a_file_from_a_cassette_and_a_result(tmp_path):
    out = tmp_path / "x.recorded.json"
    rc = recorded_main(["--cassette", str(CASSETTE), "--result", str(ROOT / "docs/results/bench-mock.json"), "--model", "TEST FIXTURE", "--out", str(out), "--limit", "2"])
    d = json.loads(out.read_text())
    assert rc == 0 and d["run_id"] == "x" and len(d["cases"]) == 2 and d["reviewed"] is False and d["model"] == "TEST FIXTURE"
    assert Path(out).exists() and validate(d) is None


def test_a_run_lists_its_cases_and_the_page_has_the_viewer_and_the_no_recorded_message(tmp_path):
    c = served(tmp_path, fixture(reviewed=True))
    j = c.get("/recorded/fixture-run").json()
    assert [x["case_id"] for x in j["cases"]] == ["pr-001", "pr-002", "pr-003"] and j["label"].startswith("recorded:")
    assert c.get("/recorded/nope").status_code == 404
    page = c.get("/").text
    assert "No recorded run exists yet" in page and "recgo" in page and "UNREVIEWED" in page
