"""Exercise 1: line numbers from a diff.

Write `parse_added_lines(diff_text)` returning {path: {new_line_number: line_text}} for every ADDED line.

Hints: a hunk header looks like `@@ -12,4 +20,6 @@`. The number after `+` is the new-file line number of the hunk's first line.
Context lines (start with a space) and added lines (`+`) advance the new-file counter; removed lines (`-`) do not.
Binary files and `\\ No newline at end of file` markers have no lines. Content like `+++ b` inside a hunk is NOT a file header:
use the hunk's declared lengths to know where it ends.
"""
import os

if os.environ.get("EXERCISE_REFERENCE"):
    from exercises.reference.ref1 import parse_added_lines  # noqa: F401
else:
    def parse_added_lines(diff_text: str) -> dict[str, dict[int, str]]:
        raise NotImplementedError("write me")
