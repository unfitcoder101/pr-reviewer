from exercises.ex1_diffparse import parse_added_lines

TWO_HUNKS = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,3 +1,4 @@
 import os
+import sys
 x = 1
 y = 2
@@ -10,2 +11,3 @@ def f():
     a = 1
+    b = 2
     return a
"""


def test_added_lines_get_new_file_numbers_across_hunks():
    assert parse_added_lines(TWO_HUNKS) == {"app.py": {2: "import sys", 12: "    b = 2"}}


def test_removed_lines_do_not_advance_the_new_counter():
    d = "--- a/x.py\n+++ b/x.py\n@@ -1,3 +1,3 @@\n a\n-b\n-c\n+d\n+e\n"
    assert parse_added_lines(d) == {"x.py": {2: "d", 3: "e"}}


def test_new_file_and_two_files():
    d = "--- /dev/null\n+++ b/n.py\n@@ -0,0 +1,2 @@\n+a\n+b\n--- a/o.py\n+++ b/o.py\n@@ -1 +1 @@\n-x\n+y\n"
    assert parse_added_lines(d) == {"n.py": {1: "a", 2: "b"}, "o.py": {1: "y"}}


def test_binary_files_and_pure_deletions_have_no_added_lines():
    d = "diff --git a/i.png b/i.png\nBinary files a/i.png and b/i.png differ\n--- a/d.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n"
    assert parse_added_lines(d) == {}


def test_no_newline_marker_is_not_a_line():
    d = "--- a/x\n+++ b/x\n@@ -1,2 +1,2 @@\n a\n-b\n\\ No newline at end of file\n+c\n\\ No newline at end of file\n"
    assert parse_added_lines(d) == {"x": {2: "c"}}


def test_content_that_looks_like_a_header_is_content():
    d = "--- a/s.sql\n+++ b/s.sql\n@@ -1,2 +1,2 @@\n--- old\n+++ new\n"
    assert parse_added_lines(d) == {"s.sql": {1: "++ new"}}


def test_hunk_header_without_length_means_one_line():
    assert parse_added_lines("--- a/x\n+++ b/x\n@@ -3 +3 @@\n-a\n+b\n") == {"x": {3: "b"}}
