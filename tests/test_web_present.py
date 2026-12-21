import httpx

from prreview.backends import Completion, GatewayBackend
from prreview.engine import review_diff
from prreview.noise import NoiseConfig
from prreview.schema import Dropped
from prreview.web.present import SuppressionEntry, one_line_why, present, suppression_log

DIFF = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,2 +1,4 @@\n def f(x):\n+    y = x / 0\n+    z = 1\n     return x\n"


class Fixed:
    def __init__(self, findings):
        self.findings = findings

    def complete(self, messages, *, run_id, request_id):
        import json
        return Completion(json.dumps({"findings": self.findings}))


def finding(**kw):
    base = {"file": "a.py", "line": 2, "side": "new", "severity": "high", "confidence": 0.9, "reason": "Divides by zero. Always raises.", "quote": "y = x / 0"}
    return {**base, **kw}


def test_gateway_backend_returns_x_served_by_and_uses_the_given_key_and_headers():
    seen = {}

    def handler(req):
        seen.update(h=dict(req.headers))
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]}, headers={"x-served-by": "groq"})
    b = GatewayBackend("http://gw", tenant="pr-reviewer", feature="review", api_key="abc", transport=httpx.MockTransport(handler), timeout=3)
    c = b.complete([{"role": "user", "content": "x"}], run_id="r", request_id="r-a0")
    assert c.served_by == "groq"
    assert seen["h"]["x-tenant"] == "pr-reviewer" and seen["h"]["x-feature"] == "review" and seen["h"]["authorization"] == "Bearer abc"


def test_one_line_why_is_the_first_sentence_on_one_line_and_bounded():
    assert one_line_why("Divides by zero. Always raises.") == "Divides by zero."
    assert "\n" not in one_line_why("line one\nline two. more")
    assert len(one_line_why("x" * 500)) <= 160
    assert one_line_why("") == "no explanation given"


def test_findings_carry_severity_and_a_why_line():
    r = review_diff(DIFF, backend=Fixed([finding()]), noise=NoiseConfig.quiet())
    out = present(r, reviewer={"backend": "mock"})
    f = out["findings"][0]
    assert f["severity"] == "high" and f["why"] == "Divides by zero." and f["line"] == 2 and f["file"] == "a.py"
    assert out["verdict"] == "request_changes" and out["reviewer"] == {"backend": "mock"}


def test_suppression_log_explains_off_diff_duplicate_and_low_confidence():
    raws = [finding(), finding(line=2, reason="Same thing, said again."), finding(line=40, quote="y = x / 0"),
            finding(line=3, severity="medium", confidence=0.2, quote="z = 1", reason="Maybe.")]
    r = review_diff(DIFF, backend=Fixed(raws), noise=NoiseConfig.quiet())
    log = present(r, reviewer={})["suppression_log"]
    cats = {e["category"] for e in log["entries"]}
    assert "duplicate" in cats and "off_diff" in cats
    assert log["counts"]["duplicate"] == 1 and log["counts"]["off_diff"] == 1 and log["counts"]["low_confidence"] == 1
    for e in log["entries"]:
        assert e["explanation"] and e["reason_code"]


def test_low_confidence_entry_names_the_threshold():
    r = review_diff(DIFF, backend=Fixed([finding(severity="medium", confidence=0.4)]), noise=NoiseConfig.quiet())
    e = suppression_log(r.dropped)[0]
    assert isinstance(e, SuppressionEntry) and e.category == "low_confidence" and "0.4" in e.explanation and "0.7" in e.explanation


def test_malformed_dropped_items_do_not_break_the_log():
    out = suppression_log([Dropped(finding={"value": "'junk'"}, reason="invalid_schema", detail="Field required")])
    assert out[0].category == "invalid" and out[0].file is None


def test_failed_review_has_an_error_and_no_verdict():
    class Boom:
        def complete(self, *a, **k):
            from prreview.backends import GatewayError
            raise GatewayError("cannot reach the gateway at http://secret-host: ConnectError")
    out = present(review_diff(DIFF, backend=Boom()), reviewer={}, hide=["http://secret-host"])
    assert out["verdict"] is None and "secret-host" not in out["error"] and out["findings"] == []
