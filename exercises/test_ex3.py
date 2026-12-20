from exercises.ex3_verdict import decide


def f(sev="high", conf=0.9, backed=True):
    return {"severity": sev, "confidence": conf, "evidence_backed": backed}


def test_high_backed_confident_blocks():
    assert decide([f()]) == "request_changes"


def test_nothing_to_report_approves():
    assert decide([]) == "approve"


def test_medium_never_blocks_even_when_confident():
    assert decide([f(sev="medium", conf=1.0)]) == "approve"


def test_unbacked_high_does_not_block():
    assert decide([f(backed=False)]) == "approve"


def test_low_confidence_high_does_not_block_and_the_boundary_counts():
    assert decide([f(conf=0.69)]) == "approve" and decide([f(conf=0.7)]) == "request_changes"


def test_one_blocker_among_many_is_enough_and_threshold_is_configurable():
    assert decide([f(sev="low"), f(sev="medium"), f()]) == "request_changes"
    assert decide([f(conf=0.5)], min_confidence=0.5) == "request_changes"
