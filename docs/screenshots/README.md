# Screenshots of the demo page

Taken by `scripts/browser_check.sh` (headless Chromium via Playwright from `~/pw-tools`, outside this repo; not a dependency), against a local server with the **rules baseline** (default) and the scripted mock (both `simulated`). Viewport 1100x900.
Run output: `docs/results/browser-verify.txt`.

1. `01-pasted-diff-bug-found.png`: a pasted diff, verdict, finding, suppression log
2. `02-sample-last-selected.png`: a seeded sample chosen from the dropdown
3. `03-prompt-injection-warning.png`: the injection sample, warning banner
4. `04-oversize-diff-error.png`: oversize diff, clear client-side error
5. `05-gateway-mode-served-by.png`: gateway mode (our scripted mock gateway, not the llm-gateway) showing the `live` badge and "live, via gateway, provider: mock" (the earlier version of this screenshot said "real model" for a mock provider; that was the bug)

**NOT tested:** Firefox, WebKit/Safari, mobile viewports and touch, any real (headed) Chrome profile, older browsers, screen readers, a page served over HTTPS from Render.
