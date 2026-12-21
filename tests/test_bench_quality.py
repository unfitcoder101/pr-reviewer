import json
from pathlib import Path

import pytest

from bench import quality
from bench.metrics import Rec

ROOT = Path(__file__).resolve().parent.parent


def rec(pr, is_bug, n_comments=0, n_match=0, found=False, verdict="approve", seed=1, config="quiet"):
    return Rec(pr, seed, config, is_bug, verdict, n_comments, n_match, found, 10, 10, 0.0, 0, {})


KINDS = {"b1": "sql", "b2": "sql", "b3": "leak", "c1": "refactor", "c2": "refactor", "c3": "docstring"}
RECS = [
    rec("b1", True, 2, 1, True), rec("b1", True, 1, 0, False),          # sql PR b1: 2 runs, found once, 3 comments, 1 right
    rec("b2", True, 1, 1, True), rec("b2", True, 1, 1, True),           # sql PR b2: found twice, 2 comments, 2 right
    rec("b3", True, 0, 0, False), rec("b3", True, 0, 0, False),         # leak: never found, silent
    rec("c1", False, 1), rec("c1", False, 0),                           # clean PR with one false alarm in 2 runs
    rec("c2", False, 0), rec("c2", False, 0), rec("c3", False, 0), rec("c3", False, 2),
]


def test_per_category_numbers_on_a_hand_checked_set():
    q = quality.category_metrics(RECS, KINDS, n_boot=50)
    sql, leak = q["by_category"]["sql"], q["by_category"]["leak"]
    assert sql["recall"]["value"] == pytest.approx(3 / 4) and sql["precision"]["value"] == pytest.approx(3 / 5)
    assert sql["n_prs"] == 2 and sql["n_runs"] == 4
    assert leak["recall"]["value"] == 0 and leak["precision"]["value"] is None            # no comments at all: precision is undefined, not 0 or 1
    assert q["overall"]["recall"]["value"] == pytest.approx(3 / 6)


def test_false_alarm_rate_is_the_share_of_clean_runs_with_any_comment():
    q = quality.category_metrics(RECS, KINDS, n_boot=50)
    assert q["clean"]["n_prs"] == 3 and q["clean"]["n_runs"] == 6
    assert q["clean"]["false_alarm_rate"]["value"] == pytest.approx(2 / 6)


def test_every_number_has_a_bootstrap_interval_that_contains_the_estimate_or_is_none():
    q = quality.category_metrics(RECS, KINDS, n_boot=200)
    cells = [q["overall"]["recall"], q["overall"]["precision"], q["clean"]["false_alarm_rate"], *[c[m] for c in q["by_category"].values() for m in ("recall", "precision")]]
    for c in cells:
        assert set(c) == {"value", "lo", "hi"}
        if c["value"] is not None and c["lo"] is not None:
            assert c["lo"] <= c["value"] + 1e-9 and c["value"] <= c["hi"] + 1e-9


def test_only_the_requested_configuration_is_counted():
    other = [rec("b1", True, 5, 0, False, config="verbose")]
    q = quality.category_metrics([*RECS, *other], KINDS, n_boot=10, config="quiet")
    assert q["by_category"]["sql"]["recall"]["value"] == pytest.approx(3 / 4)


def test_markdown_has_the_run_header_label_and_all_categories():
    q = quality.category_metrics(RECS, KINDS, n_boot=20)
    md = quality.to_markdown(q, {"label": quality.SIM_LABEL, "command": "python -m bench.quality ...", "date": "2026-12-22 10:00:00", "git_sha": "abc1234",
                                 "n_boot": 20, "seeds": 1, "config": "quiet"})
    assert "simulated, mock reviewer, local machine" in md and "abc1234" in md and "python -m bench.quality" in md and "2026-12-22" in md
    for k in ("sql", "leak"):
        assert f"| {k} |" in md
    assert "false-alarm" in md.lower()


def test_cli_writes_json_and_markdown_with_a_header_from_the_committed_cassette(tmp_path):
    out = tmp_path / "q"
    assert quality.main(["--out", str(out), "--boot", "20"]) == 0
    d = json.loads((tmp_path / "q.json").read_text())
    assert d["meta"]["label"] == "simulated, mock reviewer, local machine" and d["meta"]["git_sha"] and d["meta"]["command"].startswith("python -m bench.quality")
    assert set(d["quality"]["by_category"]) >= {"sql_concat", "off_by_one", "resource_leak"}
    assert d["quality"]["clean"]["n_prs"] == 12
    assert "REAL" not in (tmp_path / "q.md").read_text().split("\n")[0]


def test_committed_result_file_matches_a_fresh_replay():
    saved = json.loads((ROOT / "docs" / "results" / "quality-mock.json").read_text())
    fresh = quality.compute_from_cassette(ROOT / "bench" / "cassettes" / "mock-s5.jsonl", seeds=5, n_boot=saved["meta"]["n_boot"])
    for k, v in saved["quality"]["by_category"].items():
        assert fresh["by_category"][k]["recall"]["value"] == pytest.approx(v["recall"]["value"])
    assert fresh["clean"]["false_alarm_rate"]["value"] == pytest.approx(saved["quality"]["clean"]["false_alarm_rate"]["value"])
