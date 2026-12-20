"""The diff parser is the base of everything: line numbers decide what counts as 'in the diff'."""
from prreview.diffparse import parse_diff

MODIFIED = """\
diff --git a/app.py b/app.py
index 111..222 100644
--- a/app.py
+++ b/app.py
@@ -1,4 +1,5 @@
 import os
-def f(x):
-    return x
+def f(x, y=1):
+    z = x + y
+    return z
 # end
@@ -20,3 +21,3 @@ def g():
     a = 1
-    b = 2
+    b = 3
     return a + b
"""


def test_modified_file_with_two_hunks_maps_line_numbers():
    [f] = parse_diff(MODIFIED)
    assert (f.path, f.status) == ("app.py", "modified") and len(f.hunks) == 2
    assert f.added == {2: "def f(x, y=1):", 3: "    z = x + y", 4: "    return z", 22: "    b = 3"}
    assert f.removed == {2: "def f(x):", 3: "    return x", 21: "    b = 2"}
    h2 = f.hunks[1]
    assert (h2.old_start, h2.new_start, h2.header) == (20, 21, "def g():")
    ctx = [ln for ln in h2.lines if ln.kind == "ctx"]
    assert [(c.old_no, c.new_no) for c in ctx] == [(20, 21), (22, 23)]


def test_hunk_header_without_lengths_means_one_line():
    [f] = parse_diff("--- a/x.py\n+++ b/x.py\n@@ -3 +3 @@\n-a\n+b\n")
    assert f.added == {3: "b"} and f.removed == {3: "a"}


RENAME = """\
diff --git a/old name.py b/new name.py
similarity index 90%
rename from old name.py
rename to new name.py
index 1..2 100644
--- a/old name.py
+++ b/new name.py
@@ -1,2 +1,2 @@
 x = 1
-y = 2
+y = 3
"""


def test_rename_with_changes_keeps_both_paths_even_with_spaces():
    [f] = parse_diff(RENAME)
    assert (f.status, f.old_path, f.new_path, f.path) == ("renamed", "old name.py", "new name.py", "new name.py")
    assert f.added == {2: "y = 3"}


def test_pure_rename_has_no_hunks():
    [f] = parse_diff("diff --git a/a.py b/b.py\nsimilarity index 100%\nrename from a.py\nrename to b.py\n")
    assert f.status == "renamed" and f.hunks == [] and f.added == {}


def test_binary_file_is_listed_but_has_no_lines():
    text = "diff --git a/img.png b/img.png\nnew file mode 100644\nindex 0..1\nBinary files /dev/null and b/img.png differ\n"
    [f] = parse_diff(text)
    assert f.is_binary and f.status == "added" and f.added == {} and f.path == "img.png"


def test_added_and_deleted_files_use_dev_null():
    text = (
        "diff --git a/n.py b/n.py\nnew file mode 100644\n--- /dev/null\n+++ b/n.py\n@@ -0,0 +1,2 @@\n+a\n+b\n"
        "diff --git a/d.py b/d.py\ndeleted file mode 100644\n--- a/d.py\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-a\n-b\n"
    )
    new, gone = parse_diff(text)
    assert (new.status, new.path, new.added) == ("added", "n.py", {1: "a", 2: "b"})
    assert (gone.status, gone.path, gone.removed) == ("deleted", "d.py", {1: "a", 2: "b"}) and gone.added == {}


def test_no_newline_at_eof_marker_is_flagged_not_counted_as_a_line():
    text = "--- a/x\n+++ b/x\n@@ -1,2 +1,2 @@\n a\n-b\n\\ No newline at end of file\n+c\n\\ No newline at end of file\n"
    [f] = parse_diff(text)
    assert f.added == {2: "c"} and f.removed == {2: "b"}
    kinds = [(ln.kind, ln.no_newline) for ln in f.hunks[0].lines]
    assert kinds == [("ctx", False), ("del", True), ("add", True)]


def test_plain_unified_diff_without_git_header_and_multiple_files():
    text = "--- a/one.py\t2020\n+++ b/one.py\t2020\n@@ -1 +1 @@\n-a\n+b\n--- a/two.py\n+++ b/two.py\n@@ -1 +1 @@\n-c\n+d\n"
    files = parse_diff(text)
    assert [f.path for f in files] == ["one.py", "two.py"]


def test_lines_that_look_like_headers_inside_a_hunk_are_content():
    """A removed line '-- x' shows up as '--- x'; an added '++ y' as '+++ y'. They must not start a new file."""
    text = "--- a/s.sql\n+++ b/s.sql\n@@ -1,2 +1,2 @@\n--- old comment\n+++ new comment\n"
    [f] = parse_diff(text)
    assert f.removed == {1: "-- old comment"} and f.added == {1: "++ new comment"}


def test_empty_and_garbage_input_gives_no_files():
    assert parse_diff("") == [] and parse_diff("hello\nworld\n") == []


def test_crlf_content_is_preserved_without_the_carriage_return_in_the_text():
    [f] = parse_diff("--- a/x\r\n+++ b/x\r\n@@ -1 +1 @@\r\n-a\r\n+b\r\n")
    assert f.added == {1: "b"}


def test_render_lines_returns_the_exact_diff_lines_for_a_range():
    [f] = parse_diff(MODIFIED)
    assert f.cited("new", 3) == "+    z = x + y"
    assert f.cited("old", 21) == "-    b = 2"
    assert f.cited("new", 999) is None and f.cited("new", 1) is None   # line 1 is context, not a changed line
