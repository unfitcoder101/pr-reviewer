import pytest

from prreview.engine import review_diff
from prreview.rules import RULES, RulesBackend, added_lines, review_lines


def diff_with(*added: str, path: str = "app.py") -> str:
    body = "".join(f"+{a}\n" for a in added)
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1,1 +1,{1 + len(added)} @@\n def f():\n{body}"


def run(*added: str):
    return review_diff(diff_with(*added), backend=RulesBackend())


# secret-looking values are assembled at run time so the repository secret scan has nothing to flag in this file
FAKE = "prod-token-" + "7c1f93ab2e4d"
AWS = "AK" + "IAABCDEFGHIJKLMNOP"
BAD = {
    "sql_concat": ['cur = conn.execute("SELECT id FROM users WHERE name = \'" + name + "\'")',
                   'q = f"DELETE FROM t WHERE id = {tid}"', 'q = "UPDATE t SET a = %s" % a', 'q = "SELECT * FROM t WHERE x = {}".format(x)'],
    "hardcoded_secret": [f'token = "{FAKE}"', f'API_KEY = "{"abcd" + "1234efgh"}"', f'k = "{AWS}"', f'password: "{"hunter2" + "hunter2"}"'],
    "bare_except": ["except:"],
    "eval_exec": ["x = eval(user_text)", "exec(code)"],
    "shell_true": ["subprocess.run(cmd, shell=True)"],
    "tls_verify_off": ["requests.get(url, verify=False)", "ctx = ssl._create_unverified_context()", "ctx.check_hostname = False"],
    "mutable_default": ["def add(v, items=[]):", "def add(v, *, cache={}):", "async def f(a, b: list = []):", "def f(x=set()):"],
}
GOOD = [
    'cur = conn.execute("SELECT id FROM users WHERE name = ?", (name,))',
    'msg = "select a color from the list"', 'token = os.environ["API_TOKEN"]', 'token = "changeme"', 'password = ""', 'password = "<your password>"',
    "except ValueError:", "except Exception as e:", "model.eval()", "x = ast.literal_eval(text)", "subprocess.run(cmd, shell=False)",
    "requests.get(url, verify=True)", "def add(v, items=None):", "def f(x=()):", "# eval(x) is dangerous", "result = evaluate(x)",
]


@pytest.mark.parametrize("rule,lines", list(BAD.items()))
def test_each_rule_fires_on_its_bad_pattern_and_names_itself(rule, lines):
    for line in lines:
        got = review_lines([("a.py", 3, line)])
        assert [f["reason"].split("]")[0] for f in got] == ["[" + rule], line


@pytest.mark.parametrize("line", GOOD)
def test_safe_look_alikes_do_not_fire(line):
    assert review_lines([("a.py", 3, line)]) == [], line


def test_every_rule_has_a_test_pattern():
    assert {r.id for r in RULES} == set(BAD)


def test_findings_cite_the_changed_line_and_say_what_is_wrong():
    res = run("x = 1", f'token = "{FAKE}"')
    assert [(f.file, f.line, f.severity) for f in res.findings] == [("app.py", 3, "high")]
    assert "credential" in res.findings[0].reason and res.findings[0].cited == f'+token = "{FAKE}"'
    assert res.verdict == "request_changes" and not res.dropped


def test_a_medium_finding_is_shown_but_never_blocks():
    res = run("try:", "    pass", "except:")
    assert [f.severity for f in res.findings] == ["medium"] and res.verdict == "approve"


def test_unchanged_lines_are_never_reviewed():
    d = f"diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,3 +1,3 @@\n token = \"{FAKE}\"\n-x = 1\n+x = 2\n"
    res = review_diff(d, backend=RulesBackend())
    assert res.findings == [] and res.verdict == "approve"


def test_it_is_deterministic_and_makes_no_network_call(monkeypatch):
    import socket

    def no(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(socket.socket, "connect", no)
    a = run('x = eval(s)', "y = 2").model_dump()
    assert a == run('x = eval(s)', "y = 2").model_dump()


def test_multi_file_lines_are_attributed_to_the_right_file():
    d = diff_with("x = eval(s)", path="one.py") + diff_with("y = 1", "subprocess.run(c, shell=True)", path="two.py")
    res = review_diff(d, backend=RulesBackend())
    assert sorted((f.file, f.line) for f in res.findings) == [("one.py", 2), ("two.py", 3)]


def test_added_lines_reads_only_added_lines_of_the_numbered_diff():
    msgs_user = "<<<DATA:diff:abc123>>>\n=== a.py (modified)\n[new 1]   ctx\n[new 2] +added\n[old 3] -gone\n<<<END:diff:abc123>>>"
    assert added_lines(msgs_user) == [("a.py", 2, "added")]


def test_the_saved_rules_baseline_result_is_what_the_code_produces_now():
    import json

    from bench.run import ROOT, load_bench, run_bench
    prs, labels, evidence = load_bench(ROOT / "bench" / "data")
    got = run_bench(prs, labels, evidence, RulesBackend(), [1], n_boot=2000)
    saved = json.loads((ROOT / "docs" / "results" / "bench-rules.json").read_text())
    for cfg in ("quiet", "verbose"):
        for m in ("bug_found_rate", "precision", "false_block_rate", "verdict_accuracy"):
            assert got["summary"][cfg][m] == saved["summary"][cfg][m]
    assert got["quality"] == saved["quality"]
    assert saved["meta"]["label"].startswith("rules baseline, simulated") and saved["meta"]["mock_profile"] is None


def test_the_rules_do_not_fire_on_any_clean_bench_pr_but_that_is_a_property_of_these_prs_only():
    import json

    from bench.run import ROOT
    saved = json.loads((ROOT / "docs" / "results" / "bench-rules.json").read_text())
    assert saved["quality"]["clean"]["false_alarm_rate"]["value"] == 0.0
