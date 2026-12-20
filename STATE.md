# STATE (read me first if you are continuing this work without the chat)

Project: `prreview`, a PR review bot (verdict + few evidence-backed comments) and the eval that measures its noise
and accuracy. It talks to the LLM gateway in ~/dev/llm-gateway over HTTP. Python 3.13 venv: `.venv` (uv).
Rules: never read .env; never call real providers (mocks + cassettes only); do not push or deploy; do not start Docker;
plain-words commits, no Co-Authored-By, no "Generated with" footer; no fabricated numbers (saved runs only, labelled
"simulated, mock reviewer"); do not mark unexecuted work as done.

## Done and tested (see `git log`)
- diff parser (prreview/diffparse.py), schema, noise control (noise.py), verdict rule (verdict.py)
- prompt-injection hardening (sanitize.py), context builder (context.py), gateway client + cassettes (backends.py), reviewer (reviewer.py)
- evidence runner, OFF by default (evidence.py), engine, repo readers, renderers, CLI (cli.py)

## Remaining (in order)
1. bench/: PR generator, labels (separate), scripted mock reviewer, metrics + bootstrap + paired comparisons, runner, cassette, regression gate
2. run the bench, save raw results in docs/results/ with git SHA
3. mock gateway server + demo script; GitHub Action workflow (dry run by default); CI workflow
4. docs: README (result first), ADRs, THREAT-MODEL, CLAIMS, CONCEPTS, LEARN, LEARNING-ROADMAP, RUN-REAL, exercises (4)
5. coverage gate, secret scan, final verification, update this file

## Verified so far
(see the end of this file when the final pass is done)
