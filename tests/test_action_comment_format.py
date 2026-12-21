"""The text the Action would post, and what a dry run says about it. A golden test: if the comment format changes, this must be updated on purpose."""
from pathlib import Path

import yaml

from prreview import ghpost
from prreview.render import to_markdown
from prreview.schema import Dropped, Finding, ReviewResult

ROOT = Path(__file__).resolve().parent.parent

RESULT = ReviewResult(
    verdict="request_changes", reason="1 high-severity finding(s) backed by the diff, e.g. app.py:7",
    findings=[Finding(file="app.py", line=7, side="new", severity="high", confidence=0.93, reason="Builds the SQL string from user input.",
                      quote="q = 'SELECT ' + name", cited="+q = 'SELECT ' + name", evidence_backed=True)],
    dropped=[Dropped(finding={"file": "app.py", "line": 99}, reason="line_not_in_diff", detail="new line 99 of app.py was not changed"),
             Dropped(finding={"file": "app.py", "line": 7}, reason="duplicate", detail="same as app.py:7")],
    warnings=["1 added line(s) contain instruction-like text aimed at an AI reviewer; reported as findings, not obeyed"], mode="quiet")

GOLDEN = """## Review: request changes

1 high-severity finding(s) backed by the diff, e.g. app.py:7

> warning: 1 added line(s) contain instruction-like text aimed at an AI reviewer; reported as findings, not obeyed

### 1 comment (quiet mode)

**high** · `app.py:7` · confidence 0.93

Builds the SQL string from user input.

```diff
+q = 'SELECT ' + name
```

<details><summary>2 finding(s) dropped: 1 duplicate, 1 line_not_in_diff</summary>

- `app.py:99` line_not_in_diff (new line 99 of app.py was not changed)
- `app.py:7` duplicate (same as app.py:7)

</details>
"""


def test_the_comment_the_action_posts_has_exactly_this_format():
    assert to_markdown(RESULT).strip() == GOLDEN.strip()


def test_a_clean_review_comment_is_short_and_says_so():
    md = to_markdown(ReviewResult(verdict="approve", reason="no high-severity finding backed by the diff", mode="quiet"))
    assert md.startswith("## Review: approve") and "No comments (quiet mode)." in md and "<details>" not in md


def test_a_failed_review_comment_says_no_verdict_and_never_approves():
    md = to_markdown(ReviewResult(verdict=None, reason="the reviewer failed, so there is no verdict", error="gateway returned HTTP 502", mode="quiet"))
    assert md.startswith("## Review: no verdict") and "gateway returned HTTP 502" in md and "approve" not in md.lower()


def test_dry_run_message_reports_size_and_target_and_sends_nothing(tmp_path, capsys):
    f = tmp_path / "review.md"
    f.write_text(to_markdown(RESULT))
    assert ghpost.main([str(f), "--repo", "me/proj", "--pr", "12"]) == 0
    out = capsys.readouterr().out.strip()
    assert out == f"dry run: would post {len(f.read_text())} characters to me/proj#12"


def test_dry_run_is_still_a_dry_run_when_asked_to_post_without_a_token(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    f = tmp_path / "review.md"
    f.write_text("x")
    ghpost.main([str(f), "--repo", "me/proj", "--pr", "12", "--post"])
    assert capsys.readouterr().out.strip() == "dry run (no GITHUB_TOKEN): would post 1 characters to me/proj#12"


def test_workflow_only_posts_when_the_repository_variable_says_so_and_asks_for_no_write_permission():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "pr-review.yml").read_text())
    assert wf["permissions"] == {"contents": "read"}
    step = next(s for s in wf["jobs"]["review"]["steps"] if s.get("name", "").startswith("Post"))
    assert 'if [ "$POST" = "true" ]' in step["run"] and step["env"]["POST"] == "${{ vars.PRREVIEW_POST }}"
    assert "--post" in step["run"].split("else")[0] and "--post" not in step["run"].split("else")[1]


def test_action_doc_lists_the_exact_permissions_and_variables():
    doc = (ROOT / "docs" / "ACTION.md").read_text()
    for needle in ("pull-requests: write", "PRREVIEW_POST", "PRREVIEW_GATEWAY_URL", "PRREVIEW_GATEWAY_API_KEY", "contents: read", "dry run", "pull_request_target", "UNVERIFIED"):
        assert needle in doc, needle
