"""Noise control is the core idea: a finding must prove itself against the diff before anyone sees it."""
import pytest

from prreview.diffparse import parse_diff
from prreview.noise import NoiseConfig, apply_noise_control
from prreview.verdict import decide

DIFF = """\
diff --git a/calc.py b/calc.py
--- a/calc.py
+++ b/calc.py
@@ -1,5 +1,6 @@
 def avg(xs):
-    return sum(xs) / len(xs)
+    total = sum(xs)
+    return total / (len(xs) - 1)
 
 def first(xs):
-    return xs[0]
+    return xs[1]
"""
FILES = parse_diff(DIFF)


def f(line=3, sev="high", conf=0.9, quote="return total / (len(xs) - 1)", reason="divides by n-1, wrong for a mean", file="calc.py", side="new"):
    return {"file": file, "line": line, "side": side, "severity": sev, "confidence": conf, "reason": reason, "quote": quote}


def reasons(res):
    return [d.reason for d in res.dropped]


def test_a_real_finding_survives_and_carries_the_exact_diff_line():
    res = apply_noise_control([f()], FILES, NoiseConfig.quiet())
    [k] = res.kept
    assert k.cited == "+    return total / (len(xs) - 1)" and k.evidence_backed and res.dropped == []


@pytest.mark.parametrize("bad, why", [
    (f(file="other.py"), "file_not_in_diff"),
    (f(line=99), "line_not_in_diff"),
    (f(line=1, quote="def avg(xs):"), "line_not_in_diff"),            # context line: unchanged code is not 'in the diff'
    (f(quote="return total / len(xs)"), "quote_mismatch"),
    (f(quote=""), "invalid_schema"),
    ({"file": "calc.py", "line": "three"}, "invalid_schema"),
    (f(sev="critical"), "invalid_schema"),
    (f(conf=1.7), "invalid_schema"),
])
def test_every_invalid_or_hallucinated_finding_is_dropped_with_a_reason(bad, why):
    res = apply_noise_control([bad], FILES, NoiseConfig.quiet())
    assert res.kept == [] and reasons(res) == [why]


def test_removed_lines_can_be_cited_with_side_old():
    res = apply_noise_control([f(line=2, side="old", quote="return sum(xs) / len(xs)")], FILES, NoiseConfig.quiet())
    assert [k.cited for k in res.kept] == ["-    return sum(xs) / len(xs)"]


def test_partial_quote_is_accepted_when_long_enough_but_tiny_quotes_are_not():
    assert apply_noise_control([f(quote="total / (len(xs) - 1)")], FILES, NoiseConfig.quiet()).kept
    assert reasons(apply_noise_control([f(quote="xs")], FILES, NoiseConfig.quiet())) == ["quote_mismatch"]


def test_whitespace_differences_in_the_quote_do_not_matter():
    assert apply_noise_control([f(quote="return   total /  (len(xs) - 1)")], FILES, NoiseConfig.quiet()).kept


def test_duplicates_keep_the_stronger_finding_and_log_the_other():
    a = f(conf=0.8, reason="divides by n-1 which is wrong for a mean")
    b = f(conf=0.95, reason="wrong divisor: n-1 instead of n for a mean")
    res = apply_noise_control([a, b], FILES, NoiseConfig.quiet())
    assert [k.confidence for k in res.kept] == [0.95] and reasons(res) == ["duplicate"]


def test_different_problems_on_different_lines_are_not_duplicates():
    other = f(line=6, quote="return xs[1]", sev="high", reason="returns the second element instead of the first")
    res = apply_noise_control([f(), other], FILES, NoiseConfig.quiet())
    assert len(res.kept) == 2


def test_quiet_mode_drops_low_confidence_and_low_severity():
    low_conf = f(line=6, quote="return xs[1]", conf=0.4, reason="maybe the wrong index")
    low_sev = f(line=2, quote="total = sum(xs)", sev="low", conf=0.95, reason="variable name could be clearer")
    res = apply_noise_control([f(), low_conf, low_sev], FILES, NoiseConfig.quiet())
    assert len(res.kept) == 1 and sorted(reasons(res)) == ["low_confidence", "low_severity"]


def test_verbose_mode_keeps_everything_that_is_real_and_has_no_cap():
    low_conf = f(line=6, quote="return xs[1]", conf=0.4, reason="maybe the wrong index")
    low_sev = f(line=2, quote="total = sum(xs)", sev="low", conf=0.95, reason="variable name could be clearer")
    halluc = f(line=50)
    res = apply_noise_control([f(), low_conf, low_sev, halluc], FILES, NoiseConfig.verbose())
    assert len(res.kept) == 3 and reasons(res) == ["line_not_in_diff"]       # still not allowed to invent lines


def test_cap_keeps_the_most_severe_then_most_confident_and_logs_the_rest():
    fs = [f(line=2, quote="total = sum(xs)", sev="medium", conf=0.9, reason="a"),
          f(line=3, sev="high", conf=0.8, reason="b b b"),
          f(line=6, quote="return xs[1]", sev="high", conf=0.95, reason="c c c c"),
          f(line=5, quote="def first(xs):", sev="medium", conf=0.99, reason="d d d d d")]
    cfg = NoiseConfig.quiet()
    cfg.max_comments = 2
    res = apply_noise_control(fs, FILES, cfg)
    assert [(k.line, k.severity) for k in res.kept] == [(6, "high"), (3, "high")]
    assert reasons(res).count("over_cap") == 1 and reasons(res).count("line_not_in_diff") == 1


def test_nothing_is_lost_silently():
    fs = [f(), f(line=99), f(conf=0.1, line=6, quote="return xs[1]", reason="zzz"), {"junk": 1}]
    res = apply_noise_control(fs, FILES, NoiseConfig.quiet())
    assert len(res.kept) + len(res.dropped) == len(fs)
    assert all(d.reason and d.finding is not None for d in res.dropped)


def test_filter_off_is_an_ablation_that_lets_invented_lines_through_as_unchecked():
    cfg = NoiseConfig.quiet()
    cfg.hallucination_filter = False
    res = apply_noise_control([f(line=99, quote="nonsense")], FILES, cfg)
    assert len(res.kept) == 1 and res.kept[0].cited == "" and res.kept[0].evidence_backed is True   # 'backed' = unchecked


# ---- verdict -----------------------------------------------------------------------------------

def verdict_of(findings, cfg=None):
    cfg = cfg or NoiseConfig.quiet()
    return decide(apply_noise_control(findings, FILES, cfg), cfg)


def test_high_severity_evidence_backed_finding_means_request_changes():
    v = verdict_of([f()])
    assert v.verdict == "request_changes" and "high" in v.reason


def test_no_findings_means_approve():
    assert verdict_of([]).verdict == "approve"


def test_medium_severity_alone_does_not_block():
    assert verdict_of([f(sev="medium")]).verdict == "approve"


def test_a_hallucinated_high_severity_finding_cannot_block():
    assert verdict_of([f(line=99)]).verdict == "approve"


def test_low_confidence_high_severity_does_not_block():
    assert verdict_of([f(conf=0.5)]).verdict == "approve"


def test_verdict_is_the_same_in_quiet_and_verbose_and_ignores_the_cap():
    fs = [f(line=2, quote="total = sum(xs)", sev="medium", reason="a a"), f(line=3, sev="medium", conf=0.99, reason="b b b"),
          f(line=6, quote="return xs[1]", sev="high", conf=0.8, reason="c c c c")]
    quiet = NoiseConfig.quiet()
    quiet.max_comments = 1
    assert verdict_of(fs, quiet).verdict == verdict_of(fs, NoiseConfig.verbose()).verdict == "request_changes"


def test_with_the_filter_off_an_invented_high_severity_finding_can_block():
    cfg = NoiseConfig.quiet()
    cfg.hallucination_filter = False
    assert verdict_of([f(line=99)], cfg).verdict == "request_changes"
