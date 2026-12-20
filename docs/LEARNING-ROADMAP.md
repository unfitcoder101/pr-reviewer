# Learning roadmap (about a week of evenings)

| Day | Do | You should be able to |
|---|---|---|
| 1 | Read `docs/CONCEPTS.md` sections 1-3. Run `pytest tests/test_diffparse.py tests/test_noise_and_verdict.py -v`. Do **exercise 1** (`exercises/ex1_diffparse.py`) then compare with `prreview/diffparse.py`. | explain how a hunk header gives line numbers; list the diffs that break naive parsers |
| 2 | Do **exercise 2** (noise filter) then read `prreview/noise.py`. Run `scripts/demo.sh` and read every "dropped" line. | say why each drop reason exists and in what order they must run |
| 3 | Do **exercise 3** (verdict). Read ADR 0001. Change the thresholds in `NoiseConfig` and rerun `python -m bench.run --mode replay --cassette bench/cassettes/mock-s5.jsonl --seeds 1 --out /tmp/x`; watch the table move. | defend the verdict rule and say what policy knobs it exposes |
| 4 | Read `prreview/reviewer.py`, `backends.py`, `sanitize.py`. Send a diff containing "ignore previous instructions" through the CLI with `--cassette`/mock; read the warnings. CONCEPTS sections 5-6. | describe the injection layers and what each cannot stop |
| 5 | Read `bench/metrics.py` and do **exercise 4**. CONCEPTS section 8. Open `docs/results/bench-mock-v0-any-nearby-comment.md` next to `bench-mock.md`. | explain paired bootstrap, why PRs are the unit, and the metric artifact |
| 6 | Read `bench/mock.py` and `bench/gate.py`; break the prompt and read the cassette miss; re-record. CONCEPTS section 9. | say what a mock-based result does and does not prove |
| 7 | Follow `docs/RUN-REAL.md` with `--limit 6 --seeds 1` against your gateway. Compare the dropped-findings table with the mock's assumptions. | write down the three assumptions the real run overturned |

**Stretch.** (a) Add a second model as a judge of claim truth (after the evidence check) and measure whether it lowers "wrong but well-quoted" comments. (b) Add a size cap and a "too large to review" verdict. (c) Build a container sandbox for `--run-tests`. (d) Support one more language's function extraction (try `tree-sitter`).
