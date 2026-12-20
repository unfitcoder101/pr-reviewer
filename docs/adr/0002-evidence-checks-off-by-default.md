# ADR 0002: Running the PR's tests is off by default

**Status:** accepted

**Context.** Knowing which tests newly fail after a change is strong, deterministic evidence that a bug is real, and costs the model nothing to "hallucinate". But
it means **executing the code under review**. For a pull request from a stranger that is remote code execution on whatever machine runs the bot.

**Decision.** `--run-tests` is opt-in per run. It works only on a local git repo given with `--repo`, never from a diff file, and is **never** used by the GitHub Action.
It uses temporary git worktrees (the working tree is untouched), a minimal environment with no inherited secrets, and a timeout. The documentation says plainly that
this is not a sandbox. A test asserts that with the default settings no subprocess is started.

**Alternatives considered.**
- *On by default:* convenient and wrong; one hostile PR owns the runner.
- *Docker/Firecracker sandbox inside the tool:* the right answer for untrusted PRs, but a large piece of work with its own risks and out of scope here (and the brief for this project excludes starting Docker).
- *Static analysis only:* safe, but misses behaviour; could be added beside this later.

**Consequences.** The bench measures the plumbing of evidence on PRs we generated ourselves. Users reviewing untrusted PRs get no test evidence unless they add a sandbox.
The mock reviewer's reaction to evidence is an assumption, so the bench does not show that real models use evidence well (see README).
