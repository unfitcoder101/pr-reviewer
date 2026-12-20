"""The exercises must stay solvable: tests pass against the reference answers and fail against the untouched stubs."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FILES = ["exercises/test_ex1.py", "exercises/test_ex2.py", "exercises/test_ex3.py", "exercises/test_ex4.py"]


def run(file, reference):
    env = {**os.environ, "EXERCISE_REFERENCE": "1"} if reference else {k: v for k, v in os.environ.items() if k != "EXERCISE_REFERENCE"}
    return subprocess.run([sys.executable, "-m", "pytest", file, "-q", "-p", "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True, env=env)


@pytest.mark.parametrize("file", FILES)
def test_reference_answers_pass_the_exercise_tests(file):
    p = run(file, True)
    assert p.returncode == 0, p.stdout[-1500:]


@pytest.mark.parametrize("file", FILES)
def test_untouched_stubs_fail_with_not_implemented(file):
    p = run(file, False)
    assert p.returncode != 0 and "NotImplementedError" in p.stdout
