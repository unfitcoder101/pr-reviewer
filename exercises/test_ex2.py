from exercises.ex2_noise_filter import filter_findings

ADDED = {"calc.py": {2: "    total = sum(xs)", 3: "    return total / (len(xs) - 1)", 6: "    return xs[1]"}}


def f(line=3, sev="high", conf=0.9, quote="return total / (len(xs) - 1)", file="calc.py", reason="r"):
    return {"file": file, "line": line, "severity": sev, "confidence": conf, "reason": reason, "quote": quote}


def run(findings, **kw):
    kept, dropped = filter_findings(findings, ADDED, **kw)
    return kept, [(d[0], d[1]) for d in dropped]


def test_a_real_finding_is_kept():
    kept, dropped = run([f()])
    assert kept == [f()] and dropped == []


def test_each_reason():
    for bad, why in [(f(file="x.py"), "line_not_in_diff"), (f(line=99), "line_not_in_diff"), (f(quote="something else entirely"), "quote_mismatch"), ({"file": "calc.py"}, "invalid"), (f(sev="critical"), "invalid"),
                     (f(conf=2), "invalid"), (f(quote="   "), "invalid")]:
        kept, dropped = run([bad])
        assert kept == [] and [r for _, r in dropped] == [why], (bad, why, dropped)


def test_partial_quote_needs_six_characters_and_whitespace_is_normalised():
    assert run([f(quote="total / (len(xs) - 1)")])[0]
    assert run([f(quote="return    total /  (len(xs) - 1)")])[0]
    assert [r for _, r in run([f(quote="xs")])[1]] == ["quote_mismatch"]


def test_same_line_duplicates_keep_the_stronger():
    kept, dropped = run([f(conf=0.8), f(conf=0.95)])
    assert [k["confidence"] for k in kept] == [0.95] and [r for _, r in dropped] == ["duplicate"]


def test_thresholds_and_order_of_reasons():
    kept, dropped = run([f(), f(line=6, quote="return xs[1]", conf=0.3), f(line=2, quote="total = sum(xs)", sev="low", conf=0.95)])
    assert len(kept) == 1 and sorted(r for _, r in dropped) == ["low_confidence", "low_severity"]


def test_cap_keeps_the_strongest_first():
    fs = [f(line=2, quote="total = sum(xs)", sev="medium", conf=0.9), f(line=3, sev="high", conf=0.8), f(line=6, quote="return xs[1]", sev="high", conf=0.95)]
    kept, dropped = run(fs, cap=2)
    assert [k["line"] for k in kept] == [6, 3] and [r for _, r in dropped] == ["over_cap"]


def test_nothing_disappears_without_a_reason():
    fs = [f(), f(line=99), {"junk": 1}, f(conf=0.1, line=6, quote="return xs[1]")]
    kept, dropped = run(fs)
    assert len(kept) + len(dropped) == len(fs)
