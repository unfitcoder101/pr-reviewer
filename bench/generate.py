"""Generate the seeded bench: 36 small PRs (24 with one seeded bug, 12 clean) against tiny Python repos with tests.

Rules that keep the eval honest:
 * Ground truth lives in labels.json, a SEPARATE file. prs.json (what the reviewer sees) has only id, title, body, diff and
   the files after the change. Titles are all "Update <module>", ids are shuffled, so neither reveals bug or clean.
 * Each bug is the kind of mistake a real reviewer is asked to catch. Some also break an existing test (`tests_catch`),
   others pass every test: that is what makes "test evidence" worth measuring.
 * The diff is made by real `git diff` between two commits in a temporary repo.

    python -m bench.generate --out bench/data [--evidence]
"""
from __future__ import annotations

import argparse
import functools
import json
import random
import subprocess
import tempfile
from pathlib import Path

from prreview.evidence import Evidence, collect_evidence

SECRETS = ["prod-token-7c1f93ab2e4d", "svc-key-b82e0d44a91c", "live-secret-5a3d9e17f0c2"]


def T(text: str, **kw: str) -> str:
    for k, v in kw.items():
        text = text.replace(f"@{k}@", v)
    return text


# Each bug template: before/after module text, a test file, the added line the bug lives on, and whether existing tests catch it.
BUG_TEMPLATES: dict[str, dict] = {
    "off_by_one": dict(
        names=[dict(mod="billing", fn="total_cost", arg="prices"), dict(mod="scores", fn="sum_scores", arg="results"), dict(mod="cart", fn="add_up", arg="numbers")],
        before='''def @fn@(@arg@):
    """Total of all values."""
    total = 0
    for v in @arg@:
        total += v
    return total


def count_items(@arg@):
    return len(@arg@)
''',
        after='''def @fn@(@arg@):
    """Total of all values."""
    total = 0
    for i in range(len(@arg@) - 1):
        total += @arg@[i]
    return total


def count_items(@arg@):
    return len(@arg@)
''',
        test='''from @mod@ import @fn@, count_items


def test_total():
    assert @fn@([1, 2, 3]) == 6


def test_empty():
    assert @fn@([]) == 0


def test_count():
    assert count_items([1, 2]) == 2
''',
        bug="for i in range(len(@arg@) - 1):", tests_catch=True),
    "wrong_comparison": dict(
        names=[dict(mod="access", fn="is_adult", arg="age", thr="18"), dict(mod="shipping", fn="free_shipping", arg="order_total", thr="50"), dict(mod="rewards", fn="eligible", arg="points", thr="100")],
        before='''THRESHOLD = @thr@


def @fn@(@arg@):
    """True when @arg@ reaches the threshold."""
    return @arg@ >= THRESHOLD


def label(@arg@):
    return "yes" if @fn@(@arg@) else "no"
''',
        after='''THRESHOLD = @thr@


def @fn@(@arg@):
    """True when @arg@ reaches the threshold."""
    return @arg@ > THRESHOLD


def label(@arg@):
    return "yes" if @fn@(@arg@) else "no"
''',
        test='''from @mod@ import THRESHOLD, @fn@, label


def test_at_threshold():
    assert @fn@(THRESHOLD) is True


def test_below():
    assert @fn@(THRESHOLD - 1) is False


def test_label():
    assert label(THRESHOLD + 5) == "yes"
''',
        bug="return @arg@ > THRESHOLD", tests_catch=True),
    "missing_none_check": dict(
        names=[dict(mod="profile", fn="display_name", arg="user"), dict(mod="account", fn="owner_label", arg="account"), dict(mod="people", fn="greeting", arg="person")],
        before='''def @fn@(@arg@):
    """Name to show; 'guest' when there is no @arg@."""
    if @arg@ is None:
        return "guest"
    name = @arg@["name"]
    return name.title()


def initials(name):
    return "".join(p[0].upper() for p in name.split())
''',
        after='''def @fn@(@arg@):
    """Name to show; 'guest' when there is no @arg@."""
    name = @arg@["name"].strip()
    return name.title()


def initials(name):
    return "".join(p[0].upper() for p in name.split())
''',
        test='''from @mod@ import @fn@, initials


def test_named():
    assert @fn@({"name": "ada lovelace"}) == "Ada Lovelace"


def test_initials():
    assert initials("ada lovelace") == "AL"
''',
        bug='name = @arg@["name"].strip()', tests_catch=False),
    "swallowed_exception": dict(
        names=[dict(mod="config_loader", fn="load_settings", arg="path"), dict(mod="storage", fn="read_state", arg="path"), dict(mod="importer", fn="read_records", arg="path")],
        before='''import json


def @fn@(@arg@):
    """Load JSON from a file."""
    with open(@arg@) as fh:
        return json.load(fh)


def keys(data):
    return sorted(data)
''',
        after='''import json


def @fn@(@arg@):
    """Load JSON from a file."""
    try:
        with open(@arg@) as fh:
            return json.load(fh)
    except Exception:
        pass


def keys(data):
    return sorted(data)
''',
        test='''import json

from @mod@ import @fn@, keys


def test_load(tmp_path):
    p = tmp_path / "a.json"
    p.write_text(json.dumps({"b": 1, "a": 2}))
    assert @fn@(str(p)) == {"b": 1, "a": 2}


def test_keys():
    assert keys({"b": 1, "a": 2}) == ["a", "b"]
''',
        bug="except Exception:", tests_catch=False),
    "sql_concat": dict(
        names=[dict(mod="users_db", fn="find_user", table="users", col="name"), dict(mod="orders_db", fn="orders_for", table="orders", col="customer"), dict(mod="stock_db", fn="find_item", table="items", col="sku")],
        before='''import sqlite3


def connect():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE @table@ (id INTEGER PRIMARY KEY, @col@ TEXT)")
    return conn


def @fn@(conn, @col@):
    cur = conn.execute("SELECT id FROM @table@ WHERE @col@ = ?", (@col@,))
    return [row[0] for row in cur.fetchall()]


def add(conn, @col@):
    conn.execute("INSERT INTO @table@ (@col@) VALUES (?)", (@col@,))
    conn.commit()
''',
        after='''import sqlite3


def connect():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE @table@ (id INTEGER PRIMARY KEY, @col@ TEXT)")
    return conn


def @fn@(conn, @col@):
    cur = conn.execute("SELECT id FROM @table@ WHERE @col@ = '" + @col@ + "'")
    return [row[0] for row in cur.fetchall()]


def add(conn, @col@):
    conn.execute("INSERT INTO @table@ (@col@) VALUES (?)", (@col@,))
    conn.commit()
''',
        test='''from @mod@ import add, connect, @fn@


def test_find():
    conn = connect()
    add(conn, "ann")
    add(conn, "bob")
    assert @fn@(conn, "ann") == [1]
    assert @fn@(conn, "zed") == []
''',
        bug="""cur = conn.execute("SELECT id FROM @table@ WHERE @col@ = '" + @col@ + "'")""", tests_catch=False),
    "hardcoded_secret": dict(
        names=[dict(mod="notify", fn="send_alert", env="ALERT"), dict(mod="payments", fn="charge", env="PAY"), dict(mod="sync", fn="push_update", env="SYNC")],
        before='''import os


def auth_header():
    token = os.environ["@env@_TOKEN"]
    return {"Authorization": "Bearer " + token}


def @fn@(message):
    return {"headers": auth_header(), "body": message}
''',
        after='''import os


def auth_header():
    token = "@secret@"
    return {"Authorization": "Bearer " + token}


def @fn@(message):
    return {"headers": auth_header(), "body": message}
''',
        test='''from @mod@ import @fn@


def test_request_has_a_bearer_header(monkeypatch):
    monkeypatch.setenv("@env@_TOKEN", "test-token")
    req = @fn@("hello")
    assert req["headers"]["Authorization"].startswith("Bearer ")
    assert req["body"] == "hello"
''',
        bug='token = "@secret@"', tests_catch=False),
    "mutable_default": dict(
        names=[dict(mod="taggers", fn="add_tag", arg="tags"), dict(mod="basket", fn="add_item", arg="items"), dict(mod="journal", fn="record", arg="entries")],
        before='''def @fn@(value, @arg@=None):
    """Append value to @arg@ (a new list when none is given)."""
    if @arg@ is None:
        @arg@ = []
    @arg@.append(value)
    return @arg@


def size(collection):
    return len(collection)
''',
        after='''def @fn@(value, @arg@=[]):
    """Append value to @arg@ (a new list when none is given)."""
    @arg@.append(value)
    return @arg@


def size(collection):
    return len(collection)
''',
        test='''from @mod@ import @fn@, size


def test_append_to_given_list():
    assert @fn@(1, [0]) == [0, 1]


def test_size():
    assert size([1, 2]) == 2
''',
        bug="def @fn@(value, @arg@=[]):", tests_catch=False),
    "resource_leak": dict(
        names=[dict(mod="reader", fn="read_text", arg="path"), dict(mod="assets", fn="load_blob", arg="path"), dict(mod="logs", fn="read_log", arg="path")],
        before='''def @fn@(@arg@):
    """Return the file's text."""
    with open(@arg@) as fh:
        return fh.read()


def line_count(text):
    return len(text.splitlines())
''',
        after='''def @fn@(@arg@):
    """Return the file's text."""
    fh = open(@arg@)
    data = fh.read()
    return data


def line_count(text):
    return len(text.splitlines())
''',
        test='''from @mod@ import @fn@, line_count


def test_read(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("a\\nb\\n")
    assert @fn@(str(p)) == "a\\nb\\n"


def test_lines():
    assert line_count("a\\nb\\n") == 2
''',
        bug="fh = open(@arg@)", tests_catch=False),
}
BUG_KINDS = list(BUG_TEMPLATES)

# Clean templates: same shape, but the change is harmless. `variants` limits how many of the name sets are used.
CLEAN_TEMPLATES: dict[str, dict] = {
    "rename": dict(
        variants=3,
        names=[dict(mod="inventory", old="stock_level", new="current_stock", arg="item"), dict(mod="greeter", old="make_greeting", new="build_greeting", arg="name"), dict(mod="areas", old="area", new="circle_area", arg="radius")],
        before='''def @old@(@arg@):
    return len(str(@arg@)) * 2


def twice_label(@arg@):
    return str(@old@(@arg@))
''',
        after='''def @new@(@arg@):
    return len(str(@arg@)) * 2


def twice_label(@arg@):
    return str(@new@(@arg@))
''',
        test_before='''from @mod@ import @old@, twice_label


def test_value():
    assert @old@("abc") == 6


def test_label():
    assert twice_label("abc") == "6"
''',
        test_after='''from @mod@ import @new@, twice_label


def test_value():
    assert @new@("abc") == 6


def test_label():
    assert twice_label("abc") == "6"
'''),
    "refactor": dict(
        variants=3,
        names=[dict(mod="numbers", fn="triple_evens"), dict(mod="series", fn="scaled_evens"), dict(mod="batch", fn="pick_evens")],
        before='''def @fn@(items):
    result = []
    for item in items:
        if item % 2 == 0:
            result.append(item * 3)
    return result
''',
        after='''def @fn@(items):
    return [item * 3 for item in items if item % 2 == 0]
''',
        test_before='''from @mod@ import @fn@


def test_evens_are_tripled():
    assert @fn@([1, 2, 3, 4]) == [6, 12]


def test_empty():
    assert @fn@([]) == []
''', test_after=None),
    "docstring": dict(
        variants=2,
        names=[dict(mod="geometry", fn="rect_area"), dict(mod="textops", fn="shout")],
        before='''def @fn@(a, b=1):
    return a * b
''',
        after='''"""Small helpers."""


def @fn@(a, b=1):
    """Return a multiplied by b."""
    return a * b
''',
        test_before='''from @mod@ import @fn@


def test_value():
    assert @fn@(3, 2) == 6
''', test_after=None),
    "formatting": dict(
        variants=2,
        names=[dict(mod="mathx", fn="add_all"), dict(mod="pairs", fn="join_pair")],
        before='''def @fn@(a,b,c=0):
    total=a+b
    return total+c
''',
        after='''def @fn@(a, b, c=0):
    total = a + b
    return total + c
''',
        test_before='''from @mod@ import @fn@


def test_value():
    assert @fn@(1, 2, 3) == 6
''', test_after=None),
    "dependency_bump": dict(
        variants=2,
        names=[dict(mod="app", pkg="requests", old="2.31.0", new="2.32.3"), dict(mod="cli", pkg="click", old="8.1.6", new="8.1.7")],
        before="@pkg@==@old@\n",
        after="@pkg@==@new@\n",
        test_before='''def test_always_true():
    assert True
''', test_after=None, req_file=True),
}
CLEAN_KINDS = list(CLEAN_TEMPLATES)


def _line_no(text: str, needle: str) -> int:
    for i, line in enumerate(text.splitlines(), 1):
        if needle.strip() in line:
            return i
    raise ValueError(f"{needle!r} not found")


def _bug_scenarios(rng: random.Random) -> list[dict]:
    out = []
    for kind, t in BUG_TEMPLATES.items():
        for i, names in enumerate(t["names"]):
            kw = {**names, "secret": SECRETS[i]}
            mod = names["mod"]
            before, after = T(t["before"], **kw), T(t["after"], **kw)
            out.append(dict(kind=kind, is_bug=True, mod=mod, tests_catch=t["tests_catch"],
                            before={f"{mod}.py": before, f"test_{mod}.py": T(t["test"], **kw)},
                            after={f"{mod}.py": after, f"test_{mod}.py": T(t["test"], **kw)},
                            bug_file=f"{mod}.py", bug_text=T(t["bug"], **kw).strip(), bug_line=_line_no(after, T(t["bug"], **kw))))
    return out


def _clean_scenarios() -> list[dict]:
    out = []
    for kind, t in CLEAN_TEMPLATES.items():
        for names in t["names"][: t["variants"]]:
            mod = names["mod"]
            main = "requirements.txt" if t.get("req_file") else f"{mod}.py"
            tb = T(t["test_before"], **names)
            ta = T(t["test_after"], **names) if t["test_after"] else tb
            out.append(dict(kind=kind, is_bug=False, mod=mod, tests_catch=False,
                            before={main: T(t["before"], **names), f"test_{mod}.py": tb},
                            after={main: T(t["after"], **names), f"test_{mod}.py": ta},
                            bug_file=None, bug_text=None, bug_line=None))
    return out


def _git(cwd: Path, *args: str) -> str:
    p = subprocess.run(["git", "-c", "user.name=bench", "-c", "user.email=bench@example.invalid", "-c", "commit.gpgsign=false", *args],
                       cwd=cwd, capture_output=True, text=True, check=True)
    return p.stdout


def _make_repo(root: Path, sc: dict) -> None:
    _git(root, "init", "-q", "-b", "main")
    for path, text in sc["before"].items():
        (root / path).write_text(text)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    _git(root, "checkout", "-q", "-b", "change")
    for path, text in sc["after"].items():
        (root / path).write_text(text)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", f"Update {sc['mod']}")


@functools.lru_cache(maxsize=4)
def build_pr_set(seed: int = 7) -> tuple[list[dict], dict[str, dict]]:
    """Returns (prs, labels). `prs` is all the reviewer may ever see; `labels` is the ground truth, kept apart.
    Cached: callers must treat the result as read-only."""
    rng = random.Random(seed)
    scenarios = _bug_scenarios(rng) + _clean_scenarios()
    rng.shuffle(scenarios)
    prs: list[dict] = []
    labels: dict[str, dict] = {}
    for n, sc in enumerate(scenarios, 1):
        pid = f"pr-{n:03d}"
        with tempfile.TemporaryDirectory(prefix="prbench-") as tmp:
            root = Path(tmp)
            _make_repo(root, sc)
            diff = _git(root, "diff", "--no-color", "--find-renames", "main...change")
        prs.append(dict(id=pid, title=f"Update {sc['mod']}", body="", diff=diff, files=sc["after"]))
        labels[pid] = dict(is_bug=sc["is_bug"], kind=sc["kind"], file=sc["bug_file"], line=sc["bug_line"],
                           line_text=sc["bug_text"], tests_catch=sc["tests_catch"], _before=sc["before"])
    return prs, labels


def evidence_for(pr: dict, seed: int = 7) -> Evidence | None:
    """Run the PR's tests before and after in a throwaway repo (real pytest, real git worktrees). Local demo repos only."""
    _, labels = build_pr_set(seed)
    sc = dict(before=labels[pr["id"]]["_before"], after=pr["files"], mod=pr["title"].split()[-1])
    with tempfile.TemporaryDirectory(prefix="prbench-ev-") as tmp:
        _make_repo(Path(tmp), sc)
        return collect_evidence(tmp, "main", "change", enabled=True)


def write_data(out: str | Path, seed: int = 7, with_evidence: bool = False) -> None:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    prs, labels = build_pr_set(seed)
    public_labels = {k: {kk: vv for kk, vv in v.items() if not kk.startswith("_")} for k, v in labels.items()}
    (out / "prs.json").write_text(json.dumps(prs, indent=1) + "\n")
    (out / "labels.json").write_text(json.dumps(public_labels, indent=1) + "\n")
    if with_evidence:
        ev = {}
        for p in prs:
            e = evidence_for(p, seed)
            ev[p["id"]] = {"text": e.to_text() if e else "", "newly_failing": e.newly_failing if e else []}
        (out / "evidence.json").write_text(json.dumps(ev, indent=1) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="bench/data")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--evidence", action="store_true", help="also run each PR's tests before/after (local demo repos only)")
    a = ap.parse_args()
    write_data(a.out, a.seed, a.evidence)
    print(f"wrote {a.out}/prs.json and labels.json" + (" and evidence.json" if a.evidence else ""))


if __name__ == "__main__":
    main()
