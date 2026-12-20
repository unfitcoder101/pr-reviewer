import subprocess
import sys

import pytest

from prreview import evidence as ev
from prreview.evidence import Evidence, collect_evidence


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def demo_repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-b", "main")
    (r / "calc.py").write_text("def avg(xs):\n    return sum(xs) / len(xs)\n")
    (r / "test_calc.py").write_text("from calc import avg\n\ndef test_avg():\n    assert avg([2, 4]) == 3\n\ndef test_single():\n    assert avg([5]) == 5\n")
    git(r, "add", "-A")
    git(r, "commit", "-m", "base")
    git(r, "checkout", "-b", "change")
    (r / "calc.py").write_text("def avg(xs):\n    return sum(xs) / (len(xs) - 1)\n")
    git(r, "commit", "-am", "update")
    return r


def test_default_is_off_and_nothing_is_executed(monkeypatch, tmp_path):
    def forbidden(*a, **k):
        raise AssertionError("must not run any command when evidence is off")
    monkeypatch.setattr(ev.subprocess, "run", forbidden)
    assert collect_evidence(tmp_path, "main", "change") is None
    assert collect_evidence(tmp_path, "main", "change", enabled=False) is None


def test_newly_failing_tests_are_found_by_running_base_and_head_in_worktrees(demo_repo):
    e = collect_evidence(demo_repo, "main", "change", enabled=True)
    assert isinstance(e, Evidence) and e.ran
    assert e.base_failed == [] and sorted(e.newly_failing) == ["test_calc.py::test_avg", "test_calc.py::test_single"]
    text = e.to_text()
    assert "newly failing" in text and "test_calc.py::test_avg" in text
    if e.base_coverage is not None:
        assert "coverage" in text


def test_the_working_tree_is_untouched_and_worktrees_are_removed(demo_repo):
    before = subprocess.run(["git", "status", "--porcelain"], cwd=demo_repo, capture_output=True, text=True).stdout
    collect_evidence(demo_repo, "main", "change", enabled=True)
    assert subprocess.run(["git", "status", "--porcelain"], cwd=demo_repo, capture_output=True, text=True).stdout == before
    assert len(subprocess.run(["git", "worktree", "list"], cwd=demo_repo, capture_output=True, text=True).stdout.strip().splitlines()) == 1


def test_test_commands_do_not_inherit_secrets_from_the_environment(demo_repo, monkeypatch):
    monkeypatch.setenv("GATEWAY_API_KEY", "super-secret")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "super-secret")
    (demo_repo / "test_env.py").write_text("import os\n\ndef test_env_is_clean():\n    assert 'super-secret' not in ' '.join(os.environ.values())\n")
    git(demo_repo, "add", "-A")
    git(demo_repo, "commit", "-m", "env test")
    git(demo_repo, "branch", "-f", "main", "HEAD")           # base == head, only checking the env test passes
    e = collect_evidence(demo_repo, "main", "change", enabled=True)
    assert e and "test_env.py::test_env_is_clean" not in e.newly_failing and "test_env.py::test_env_is_clean" not in e.base_failed


def test_timeout_is_reported_not_raised(demo_repo):
    (demo_repo / "test_slow.py").write_text("import time\n\ndef test_slow():\n    time.sleep(30)\n")
    git(demo_repo, "add", "-A")
    git(demo_repo, "commit", "-m", "slow")
    e = collect_evidence(demo_repo, "main", "change", enabled=True, timeout=2)
    assert e is not None and e.notes and "timed out" in " ".join(e.notes)


def test_no_tests_is_reported_honestly(tmp_path):
    r = tmp_path / "r"
    r.mkdir()
    git(r, "init", "-b", "main")
    (r / "a.py").write_text("x = 1\n")
    git(r, "add", "-A")
    git(r, "commit", "-m", "b")
    git(r, "checkout", "-b", "c")
    (r / "a.py").write_text("x = 2\n")
    git(r, "commit", "-am", "c")
    e = collect_evidence(r, "main", "c", enabled=True)
    assert e is not None and e.newly_failing == [] and "no tests" in e.to_text().lower()


def test_python_used_for_tests_is_the_current_interpreter():
    assert ev.PYTHON == sys.executable
