# LEARN.md: what building this taught (a running log)

Read with `docs/CONCEPTS.md` (the ideas) and `docs/LEARNING-ROADMAP.md` (the order). This file is the honest diary: what was surprising, what broke, why.

## Problem in one paragraph
A PR review bot fails by being loud and wrong, not by being quiet. Models invent lines, repeat themselves, nitpick, and can be steered by the text they review. So the work is
mostly *after* the model: check every claim against the diff, trim, and decide the verdict in code. Then you must measure it without fooling yourself.

## Order I built it in, and why
1. Diff parser (everything depends on line numbers). 2. Finding schema, noise control, verdict (the core idea). 3. Injection hardening and context. 4. Gateway client, cassettes, reviewer. 5. Evidence runner (off by default). 6. Bench: generator, labels apart, metrics, mock reviewer, runner, gate. 7. Mock gateway + demo, GitHub Action, CI. 8. Docs and exercises.
(The brief said to build the eval first; I built the product core first because the eval needs something to score. The bench's interfaces were designed before it was written.)

## Things that went wrong, and what they teach
- **My own tests had off-by-one errors in the line numbers** (twice: a test diff header disagreed with the fixture, and I miscounted lines in a 6-line diff). A test that disagrees with the parser is a fact to investigate; here the parser was right. Count by hand before trusting either.
- **A leak test that flagged the word "formatting".** The check "no label word in any request" matched a clean-PR kind name that is also an ordinary word in the system prompt. Fix: strict on identifiers that cannot occur by accident (`off_by_one`, `is_bug`), and strict on run ids and titles for the one-word kinds.
- **The first bench metric was wrong.** Any comment within two lines of the bug counted as a catch, so verbose and no-filter beat the mock's own 75% detection. That is the tell: a number that exceeds what the generator can produce. `scripts/verbose_gain.py` showed the extra catches were all vague, low-confidence comments. I changed the rule (medium or high severity), kept the old result, and the README says so.
- **A real crash found only by testing the entry point:** `bench.run --mode gateway --record` raised an unbound variable. The path a user takes for the first real run was the untested one. Test the entry points, not just the functions.
- **A statistical test bound that was too tight** (the bootstrap lower bound hit exactly 0.55). Bounds on random quantities need slack; determinism comes from seeds, not from tight asserts.
- **A design choice made before coding, not after a failure:** the verdict reads the survivors *before* display limits. Reading the displayed comments would have made verbose and quiet disagree and let a cap hide the blocking finding, so that version was never built; the tests pin the chosen behaviour.

## What the numbers say, and the trap in them
The evidence check removes most of the damage in the simulated bench, but the *size* of the effect is the mock's assumed invention rate wearing a costume. If you remember one thing: **a simulated result measures the mechanism under assumptions; it is not evidence about a model.** The useful outputs are the shape (what trades against what) and the questions it tells you to ask a real run (`docs/RUN-REAL.md` section 5).

## How to reproduce everything
```bash
uv venv -p 3.13 .venv && uv pip install -p .venv -r requirements-dev.txt -e .
.venv/bin/pytest                         # all tests (includes the demo, evidence runs and the exercises check)
scripts/demo.sh                          # bug PR + clean PR against the local mock gateway
.venv/bin/python -m bench.gate           # replay gate
.venv/bin/python -m bench.run --mode mock --seeds 5 --out /tmp/mine --record /tmp/mine.jsonl
```

## How to break it (on purpose, to learn)
Change `LOCATION_TOLERANCE`; set `min_confidence=1.0`; edit the system prompt and run the gate; put `ignore previous instructions` in a diff; turn the filter off in `NoiseConfig`; make `parse_diff` count removed lines; run `--run-tests` on a repo whose test reads your home directory (do not do this on a repo you do not own).

## Interview questions (with the answer's key idea)
**Beginner.** *Why not just print what the model says?* Models invent lines and repeat themselves; people stop reading. *Why is the verdict not the model's?* Injection and testability. *What does the retry do?* Fixes chatty JSON once; more would hide a broken prompt.
**Intermediate.** *Why quote the line, not only number it?* Numbers are what models get wrong; the quote is verifiable. *Why does verbose not change the verdict?* The verdict reads survivors before display limits. *Why bootstrap PRs?* Seeds of a PR are correlated. *What is paired about the comparison?* Same PRs, same raw model output (or same random draws); differences are not drowned by PR variation.
**Advanced.** *The check passes a false but well-quoted claim: what next?* A judge model on the claim, test evidence, static analysis; measure each against cost. *How would you sandbox the tests?* No network, no secrets, read-only mount, resource limits, a throwaway VM. *How would you know the confidence is calibrated?* Bin confidences against outcomes on a real labelled set. *What would make you not trust a big filter effect?* It is driven by an assumed invention rate; get the real one.

## Rebuild exercises
`exercises/README.md`: diff parser, noise filter, verdict rule, metrics. Do them in order, run the tests, then read the real code.
