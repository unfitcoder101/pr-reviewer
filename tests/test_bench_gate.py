import json
from pathlib import Path

import pytest

from bench.gate import check, main, measure
from prreview.backends import CassetteMiss

ROOT = Path(__file__).resolve().parent.parent
CASSETTE = ROOT / "bench" / "cassettes" / "mock-s5.jsonl"
BASELINE = ROOT / "bench" / "baseline.json"


def test_committed_cassette_replays_to_the_committed_baseline():
    got = measure(CASSETTE, seeds=5)
    base = json.loads(BASELINE.read_text())
    assert check(got, base) == []
    assert got["bug_found_rate"] == pytest.approx(base["bug_found_rate"])      # replay is deterministic


def test_baseline_matches_the_saved_bench_result():
    saved = json.loads((ROOT / "docs" / "results" / "bench-mock.json").read_text())["summary"]["quiet"]
    base = json.loads(BASELINE.read_text())
    for m in ("bug_found_rate", "verdict_accuracy", "comments_per_clean_pr", "precision", "false_block_rate"):
        assert base[m] == pytest.approx(saved[m]["value"]), m


@pytest.mark.parametrize("metric, worse", [("bug_found_rate", -0.10), ("verdict_accuracy", -0.10), ("precision", -0.10),
                                           ("comments_per_clean_pr", +0.30), ("false_block_rate", +0.10)])
def test_gate_fails_on_each_kind_of_regression_and_names_it(metric, worse):
    base = json.loads(BASELINE.read_text())
    got = dict(base)
    got[metric] = base[metric] + worse
    problems = check(got, base)
    assert len(problems) == 1 and metric in problems[0]


def test_small_noise_inside_the_tolerance_passes():
    base = json.loads(BASELINE.read_text())
    got = dict(base, bug_found_rate=base["bug_found_rate"] - 0.01, comments_per_clean_pr=base["comments_per_clean_pr"] + 0.02)
    assert check(got, base) == []


def test_a_changed_prompt_is_a_loud_cassette_miss_not_a_silent_pass(monkeypatch):
    import prreview.reviewer as rv
    monkeypatch.setattr(rv, "SYSTEM_PROMPT", rv.SYSTEM_PROMPT + " Also be nice.")
    with pytest.raises(CassetteMiss, match="re-record"):
        measure(CASSETTE, seeds=1)


def test_main_exit_codes(tmp_path, capsys):
    assert main(["--cassette", str(CASSETTE), "--baseline", str(BASELINE), "--seeds", "5"]) == 0
    bad = tmp_path / "b.json"
    base = json.loads(BASELINE.read_text())
    bad.write_text(json.dumps(dict(base, precision=1.0, bug_found_rate=1.0)))
    assert main(["--cassette", str(CASSETTE), "--baseline", str(bad), "--seeds", "5"]) == 1
    assert "REGRESSION" in capsys.readouterr().out


# ---- per-category and false-alarm rules, and the CI-configurable thresholds ------------------------------------------------

def test_baseline_has_category_and_false_alarm_numbers():
    base = json.loads(BASELINE.read_text())
    assert "false_alarm_rate" in base and {"sql_concat", "off_by_one"} <= set(base["by_category"])
    assert set(base["by_category"]["sql_concat"]) == {"recall", "precision"}


def test_a_category_recall_drop_fails_and_names_the_category():
    base = json.loads(BASELINE.read_text())
    got = json.loads(json.dumps(base))
    got["by_category"]["sql_concat"]["recall"] = base["by_category"]["sql_concat"]["recall"] - 0.5
    problems = check(got, base)
    assert len(problems) == 1 and "sql_concat" in problems[0] and "recall" in problems[0]


def test_category_drops_inside_the_category_tolerance_pass_and_the_tolerance_is_configurable():
    base = json.loads(BASELINE.read_text())
    got = json.loads(json.dumps(base))
    got["by_category"]["sql_concat"]["recall"] = base["by_category"]["sql_concat"]["recall"] - 0.10
    assert check(got, base) == []
    assert len(check(got, base, max_category_drop=0.05)) == 1


def test_false_alarm_rise_fails_and_missing_new_keys_in_an_old_baseline_are_skipped():
    base = json.loads(BASELINE.read_text())
    assert len(check(dict(base, false_alarm_rate=base["false_alarm_rate"] + 0.2), base)) == 1
    old = {k: v for k, v in base.items() if k not in ("false_alarm_rate", "by_category")}
    assert check(base, old) == []


def test_max_drop_sets_the_overall_precision_and_recall_tolerance():
    base = json.loads(BASELINE.read_text())
    got = dict(base, precision=base["precision"] - 0.04, bug_found_rate=base["bug_found_rate"] - 0.04)
    assert len(check(got, base)) == 2                                   # defaults: 0.03 and 0.02
    assert check(got, base, max_drop=0.05) == []
    assert len(check(got, base, max_drop=0.01)) == 2


def test_cli_accepts_the_thresholds_the_ci_passes(capsys):
    assert main(["--cassette", str(CASSETTE), "--baseline", str(BASELINE), "--seeds", "5", "--max-drop", "0.03", "--max-category-drop", "0.15"]) == 0
