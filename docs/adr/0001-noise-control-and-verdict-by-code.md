# ADR 0001: Noise control after the model, and the verdict computed by code

**Status:** accepted

**Context.** An LLM reviewer's usual failure is not missing bugs, it is noise: invented line numbers, vague nitpicks, five comments where one matters. People
stop reading a bot that cries wolf. We also cannot trust the model to decide "approve".

**Decision.** The model only proposes findings (validated JSON). Code decides what a human sees and the verdict:
1. schema check; 2. evidence check (file, line and quoted code must exist in the diff, else drop); 3. dedupe; 4. confidence/severity thresholds (quiet mode);
5. cap (default 3). Every removal is logged with a reason. The verdict is `request_changes` only if a **high-severity, evidence-backed, confident** finding survives
steps 1-3; display limits (thresholds, cap, quiet or verbose) do not change it.

**Why this and not the alternatives.**
- *Ask the model to be careful / self-verify:* cheap, but it is the same model that invented the line. A deterministic check against the diff cannot be talked out of the truth.
- *Second model as judge:* doubles cost and adds a second source of invention; worth trying later for the claim itself, not for the location.
- *Let the model output a verdict:* injectable (see ADR 0003 and the threat model) and impossible to test.
- *Verdict from the displayed comments:* then verbose and quiet would disagree and a cap could hide the blocking finding. We chose a verdict independent of display.

**Consequences.** (+) Fewer, verifiable comments; every drop is explainable; the filter is measurable in the bench (`quiet_no_filter` ablation).
(-) Recall can drop when the model misnumbers a line (`quote_mismatch`) or reports a real bug with low confidence; the bench reports both.
(-) The check proves location, not truth: a wrong but well-quoted comment passes.
**Measured:** see the README table and `docs/results/bench-mock.md` (simulated, mock reviewer; the size of the effect depends on an assumed invention rate).
