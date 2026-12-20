import json
import re
from pathlib import Path

from bench.metrics import summarize
from bench.mock import MockProfile, ScriptedMockBackend, parse_rendered_diff
from bench.run import CONFIGS, load_bench, run_bench
from prreview.backends import CassetteBackend, Completion, RecordingBackend
from prreview.diffparse import parse_diff
from prreview.engine import review_diff

DATA = Path(__file__).resolve().parent.parent / "bench" / "data"


class Capture:
    """Wraps a backend and remembers every request (everything the reviewer could ever see, incl. ids)."""
    def __init__(self, inner):
        self.inner, self.seen = inner, []

    def complete(self, messages, *, run_id, request_id):
        self.seen.append({"messages": messages, "run_id": run_id, "request_id": request_id})
        return self.inner.complete(messages, run_id=run_id, request_id=request_id)


def small():
    prs, labels, evidence = load_bench(DATA)
    return prs[:8], labels, evidence


def test_labels_never_appear_in_any_request():
    prs, labels, evidence = small()
    cap = Capture(ScriptedMockBackend(labels, MockProfile()))
    run_bench(prs, labels, evidence, cap, seeds=[1], n_boot=10)
    assert len(cap.seen) >= 8 * 2
    kinds = {v["kind"] for v in labels.values()}
    in_text = {"is_bug", "tests_catch", "line_text", "labels.json", "ground truth", "bug_file", "bench/data"} | {k for k in kinds if "_" in k}
    for req in cap.seen:
        blob = json.dumps(req["messages"])
        assert not [w for w in in_text if w in blob], (req["run_id"], [w for w in in_text if w in blob])
        meta = json.dumps([req["run_id"], req["request_id"]])               # ids must not name a kind, even a one-word kind
        assert not [k for k in kinds if k in meta]
        assert re.fullmatch(r"pr-\d{3}-s\d+-(plain|ev)", req["run_id"]) and re.fullmatch(r"pr-\d{3}-s\d+-(plain|ev)-a[01]", req["request_id"])


def test_the_reviewer_never_receives_the_labels_object_only_the_mock_does():
    import inspect

    from prreview import engine, reviewer
    for mod in (engine, reviewer):
        src = inspect.getsource(mod)
        assert "labels" not in src.replace("labels:", "")


def test_parse_rendered_diff_roundtrips_what_the_context_builder_prints():
    prs, _, _ = small()
    from prreview.context import render_diff
    files = parse_diff(prs[0]["diff"])
    parsed = parse_rendered_diff(render_diff(files))
    for f in files:
        assert parsed[f.path]["new"] == f.added and parsed[f.path]["old"] == f.removed


def test_mock_is_deterministic_per_pr_and_seed_and_varies_across_seeds():
    prs, labels, _ = small()
    def raw(seed):
        from prreview.context import build_context
        from prreview.reviewer import build_messages
        msgs = build_messages(ctx=build_context(parse_diff(prs[0]["diff"]), None), title="t", body="", evidence=None)
        return ScriptedMockBackend(labels, MockProfile(p_bad_json=0.0)).complete(msgs, run_id=f"{prs[0]['id']}-s{seed}-plain", request_id="x-a0").content
    assert raw(1) == raw(1)
    assert len({raw(s) for s in range(1, 12)}) > 1


def test_with_certain_detection_a_bug_is_found_at_its_label_and_a_clean_pr_gets_no_bug_comment():
    prs, labels, evidence = load_bench(DATA)
    prof = MockProfile(p_detect=1.0, p_misnumber=0, p_hallucination=0, p_nitpick=0, p_false_high=0, p_duplicate=0, p_bad_json=0, p_medium_detect=0)
    res = run_bench(prs, labels, evidence, ScriptedMockBackend(labels, prof), seeds=[1], n_boot=10)
    q = [r for r in res["records"] if r["config"] == "quiet"]
    assert all(r["found"] for r in q if r["is_bug"]) and all(r["n_comments"] == 0 for r in q if not r["is_bug"])
    assert all(r["verdict"] == ("request_changes" if r["is_bug"] else "approve") for r in q)


def test_evidence_can_only_help_where_tests_fail_and_never_hurts_detection():
    prs, labels, evidence = load_bench(DATA)
    res = run_bench(prs, labels, evidence, ScriptedMockBackend(labels, MockProfile()), seeds=[1, 2, 3], n_boot=10)
    by = {(r["pr_id"], r["seed"], r["config"]): r for r in res["records"]}
    for (pid, seed, cfg), r in by.items():
        if cfg == "quiet" and r["is_bug"] and r["found"]:
            assert by[(pid, seed, "quiet_with_evidence")]["found"]          # coupling: same random draws, higher threshold
        if cfg == "quiet" and r["is_bug"] and not evidence[pid]["newly_failing"]:
            assert by[(pid, seed, "quiet_with_evidence")]["found"] == r["found"]   # silent evidence changes nothing


def test_filter_off_never_has_fewer_comments_and_verbose_never_has_fewer_than_quiet():
    prs, labels, evidence = load_bench(DATA)
    res = run_bench(prs, labels, evidence, ScriptedMockBackend(labels, MockProfile()), seeds=[1, 2], n_boot=10)
    by = {(r["pr_id"], r["seed"], r["config"]): r for r in res["records"]}
    for (pid, seed, cfg), r in by.items():
        if cfg == "quiet":
            assert by[(pid, seed, "verbose")]["n_comments"] >= r["n_comments"]
            assert by[(pid, seed, "quiet_no_filter")]["n_comments"] >= r["n_comments"]


def test_bad_json_first_reply_is_retried_and_counted():
    prs, labels, evidence = small()
    res = run_bench(prs, labels, evidence, ScriptedMockBackend(labels, MockProfile(p_bad_json=1.0)), seeds=[1], n_boot=10)
    assert all(r["retries"] == 1 and not r["error"] for r in res["records"])


def test_run_bench_summary_matches_summarize_on_the_records_and_has_paired_comparisons():
    prs, labels, evidence = small()
    res = run_bench(prs, labels, evidence, ScriptedMockBackend(labels, MockProfile()), seeds=[1, 2], n_boot=50)
    assert set(res["summary"]) == set(CONFIGS)
    from bench.metrics import Rec
    recs = [Rec(**{k: v for k, v in r.items()}) for r in res["records"] if r["config"] == "quiet"]
    assert res["summary"]["quiet"]["bug_found_rate"]["value"] == summarize(recs)["bug_found_rate"]
    assert {c["a"] + "->" + c["b"] for c in res["paired"]} == {"quiet->verbose", "quiet->quiet_no_filter", "quiet->quiet_with_evidence"}


def test_record_then_replay_gives_identical_records(tmp_path):
    prs, labels, evidence = small()
    path = tmp_path / "c.jsonl"
    live = run_bench(prs, labels, evidence, RecordingBackend(ScriptedMockBackend(labels, MockProfile()), path), seeds=[1, 2], n_boot=10)
    replay = run_bench(prs, labels, evidence, CassetteBackend(path), seeds=[1, 2], n_boot=10)
    strip = lambda rs: [{k: v for k, v in r.items() if k != "latency_s"} for r in rs]  # noqa: E731
    assert strip(live["records"]) == strip(replay["records"])


def test_quiet_result_in_the_bench_equals_what_the_product_engine_returns():
    prs, labels, evidence = small()
    from prreview.context import DictRepo
    pr = prs[0]
    backend = ScriptedMockBackend(labels, MockProfile())
    res = run_bench([pr], labels, evidence, backend, seeds=[1], n_boot=10)
    rec = next(r for r in res["records"] if r["config"] == "quiet")
    out = review_diff(pr["diff"], backend=ScriptedMockBackend(labels, MockProfile()), title=pr["title"], body=pr["body"],
                      repo=DictRepo(pr["files"]), run_id=f"{pr['id']}-s1-plain")
    assert (out.verdict, len(out.findings)) == (rec["verdict"], rec["n_comments"])


def test_unused_completion_type_is_exported():
    assert Completion("x").content == "x"


def test_a_low_severity_comment_near_the_bug_does_not_count_as_catching_it():
    from bench.run import _matches
    from prreview.schema import Finding
    label = {"is_bug": True, "file": "a.py", "line": 10}
    def mk(sev, line=10, file="a.py", side="new"):
        return Finding(file=file, line=line, side=side, severity=sev, confidence=0.9, reason="r", quote="q")
    assert _matches(mk("high"), label) and _matches(mk("medium", line=12), label)
    assert not _matches(mk("low"), label) and not _matches(mk("high", line=13), label)
    assert not _matches(mk("high", file="b.py"), label) and not _matches(mk("high", side="old"), label)
    assert not _matches(mk("high"), {**label, "is_bug": False})
