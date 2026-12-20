import ast
import json
import subprocess

from bench.generate import BUG_KINDS, CLEAN_KINDS, build_pr_set, evidence_for, write_data
from prreview.diffparse import parse_diff


def test_set_has_36_prs_24_bug_and_12_clean_with_every_kind_present():
    prs, labels = build_pr_set(seed=7)
    assert len(prs) == 36 and sum(v["is_bug"] for v in labels.values()) == 24
    assert {v["kind"] for v in labels.values() if v["is_bug"]} == set(BUG_KINDS)
    assert {v["kind"] for v in labels.values() if not v["is_bug"]} == set(CLEAN_KINDS)
    assert [p["id"] for p in prs] == [f"pr-{i:03d}" for i in range(1, 37)]


def test_generation_is_deterministic_and_seed_changes_the_order():
    a, la = build_pr_set(seed=7)
    b, lb = build_pr_set(seed=7)
    c, lc = build_pr_set(seed=8)
    assert a == b and la == lb
    assert [la[p["id"]]["kind"] for p in a] != [lc[p["id"]]["kind"] for p in c]


def test_every_pr_diff_parses_and_python_files_compile():
    prs, _ = build_pr_set(seed=7)
    for p in prs:
        assert parse_diff(p["diff"]), p["id"]
        for path, text in p["files"].items():
            if path.endswith(".py"):
                ast.parse(text)


def test_bug_labels_point_at_an_added_line_with_the_expected_text():
    prs, labels = build_pr_set(seed=7)
    for p in prs:
        lab = labels[p["id"]]
        if not lab["is_bug"]:
            assert lab["file"] is None and lab["line"] is None
            continue
        added = {f.path: f.added for f in parse_diff(p["diff"])}[lab["file"]]
        assert lab["line"] in added and added[lab["line"]].strip() == lab["line_text"].strip(), p["id"]


def test_titles_and_ids_are_neutral_and_labels_never_appear_in_the_pr_data():
    prs, labels = build_pr_set(seed=7)
    assert all(__import__("re").fullmatch(r"Update \w+", p["title"]) for p in prs)
    blob = json.dumps(prs)
    for kind in [*BUG_KINDS, *CLEAN_KINDS]:
        assert kind not in blob, kind
    for key in ("is_bug", "line_text", "tests_catch"):
        assert key not in blob
    assert set(prs[0]) == {"id", "title", "body", "diff", "files"}
    assert len({p["title"] for p in prs}) == 36                      # unique, and not shared between bug and clean PRs


def test_write_data_puts_labels_in_their_own_file(tmp_path):
    write_data(tmp_path, seed=7)
    assert {p.name for p in tmp_path.iterdir()} == {"prs.json", "labels.json"}
    assert "is_bug" not in (tmp_path / "prs.json").read_text() and "is_bug" in (tmp_path / "labels.json").read_text()


def test_evidence_matches_whether_the_existing_tests_can_see_the_bug():
    """Some seeded bugs break an existing test (evidence helps), others pass all tests (evidence is silent)."""
    prs, labels = build_pr_set(seed=7)
    by_kind: dict[str, dict] = {}
    for p in prs:
        by_kind.setdefault(labels[p["id"]]["kind"], p)
    for kind, expect_fail in (("off_by_one", True), ("wrong_comparison", True), ("sql_concat", False), ("resource_leak", False)):
        ev = evidence_for(by_kind[kind])
        assert ev is not None and bool(ev.newly_failing) is expect_fail, kind
    assert labels[by_kind["off_by_one"]["id"]]["tests_catch"] is True and labels[by_kind["sql_concat"]["id"]]["tests_catch"] is False
    clean = evidence_for(by_kind["rename"])
    assert clean is not None and clean.newly_failing == []


def test_git_is_available_for_the_generator():
    assert subprocess.run(["git", "--version"], capture_output=True).returncode == 0
