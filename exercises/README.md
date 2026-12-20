# Exercises: rebuild the four core pieces yourself

Each exercise is a stub (`ex1_...py` to `ex4_...py`) plus tests that describe the behaviour. Write the function, run the tests,
and only then compare with the real code in `prreview/` and `bench/`. The reference answers (simplified, in `reference/`) exist so the
tests are proven to be satisfiable, so try first.

| # | You write | Tests | Then compare with |
|---|---|---|---|
| 1 | `parse_added_lines(diff_text)`: path -> {new line number: text} for added lines | `test_ex1.py` | `prreview/diffparse.py` |
| 2 | `filter_findings(findings, added, ...)`: evidence check, dedupe, threshold, cap, with a reason for every drop | `test_ex2.py` | `prreview/noise.py` |
| 3 | `decide(findings)`: the verdict rule | `test_ex3.py` | `prreview/verdict.py` |
| 4 | `rates(records)` and `bootstrap_mean_ci(values)` | `test_ex4.py` | `bench/metrics.py` |

```bash
.venv/bin/pytest exercises/test_ex1.py          # your stub: fails with NotImplementedError until you write it
EXERCISE_REFERENCE=1 .venv/bin/pytest exercises  # proves the tests are satisfiable (uses the reference answers)
```
`tests/test_exercises.py` runs both commands in CI, so the exercises cannot silently rot.

Rules of thumb while you work: print the intermediate structure when a test fails; write the smallest thing that passes one test,
then the next; do not read the reference until you have a failing test you cannot explain.
