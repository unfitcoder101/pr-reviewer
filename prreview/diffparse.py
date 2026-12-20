"""Parse a unified diff (git or plain) into files, hunks and numbered lines.

Why this matters: every later step asks "is this line really in the diff?". Line numbers come from the
hunk headers (@@ -old,len +new,len @@) and are counted line by line; the hunk lengths tell us where a
hunk ends, so content lines that merely LOOK like headers ("--- x", "+++ y") are never misread.

Rebuild exercise: exercises/01_diffparse.py
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")


@dataclass
class Line:
    kind: str                      # "add" | "del" | "ctx"
    text: str                      # without the leading +/-/space
    old_no: int | None
    new_no: int | None
    no_newline: bool = False       # followed by "\ No newline at end of file"


@dataclass
class Hunk:
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    header: str
    lines: list[Line] = field(default_factory=list)


@dataclass
class FileDiff:
    old_path: str | None = None
    new_path: str | None = None
    status: str = "modified"       # modified | added | deleted | renamed
    is_binary: bool = False
    hunks: list[Hunk] = field(default_factory=list)

    @property
    def path(self) -> str:
        return (self.new_path if self.status != "deleted" else self.old_path) or self.new_path or self.old_path or ""

    @property
    def added(self) -> dict[int, str]:
        return {ln.new_no: ln.text for h in self.hunks for ln in h.lines if ln.kind == "add" and ln.new_no}

    @property
    def removed(self) -> dict[int, str]:
        return {ln.old_no: ln.text for h in self.hunks for ln in h.lines if ln.kind == "del" and ln.old_no}

    def cited(self, side: str, no: int) -> str | None:
        """The exact diff line ('+text' or '-text') for a changed line, or None if that line is not changed."""
        if side == "new":
            text = self.added.get(no)
            return None if text is None else "+" + text
        text = self.removed.get(no)
        return None if text is None else "-" + text


def _clean_path(p: str) -> str | None:
    p = p.split("\t")[0].strip()
    if p == "/dev/null":
        return None
    if p.startswith('"') and p.endswith('"'):
        p = p[1:-1]
    return p[2:] if p[:2] in ("a/", "b/") else p


def _split_git_header(rest: str) -> tuple[str, str]:
    """'a/x b/y' -> ('x', 'y'). Paths may contain spaces; when both halves are equal we split in the middle."""
    m = re.fullmatch(r"a/(.+) b/(.+)", rest)
    if m:
        a, b = m.groups()
        if a == b:
            return a, b
    half = (len(rest) - 1) // 2
    left, right = rest[:half], rest[half + 1:]
    return (_clean_path(left) or left), (_clean_path(right) or right)


def parse_diff(text: str) -> list[FileDiff]:
    files: list[FileDiff] = []
    cur: FileDiff | None = None
    hunk: Hunk | None = None
    old_left = new_left = 0        # lines still expected in the current hunk
    old_no = new_no = 0
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        in_hunk = hunk is not None and (old_left > 0 or new_left > 0)
        if in_hunk and hunk is not None:
            if line.startswith("\\"):                      # "\ No newline at end of file"
                if hunk.lines:
                    hunk.lines[-1].no_newline = True
                continue
            tag, body = (line[:1], line[1:]) if line else (" ", "")
            if tag == "+":
                hunk.lines.append(Line("add", body, None, new_no))
                new_no += 1
                new_left -= 1
            elif tag == "-":
                hunk.lines.append(Line("del", body, old_no, None))
                old_no += 1
                old_left -= 1
            else:
                hunk.lines.append(Line("ctx", body, old_no, new_no))
                old_no += 1
                new_no += 1
                old_left -= 1
                new_left -= 1
            continue
        if line.startswith("\\") and hunk is not None and hunk.lines:   # marker after the last counted line
            hunk.lines[-1].no_newline = True
            continue
        if line.startswith("diff --git "):
            cur = FileDiff()
            cur.old_path, cur.new_path = _split_git_header(line[len("diff --git "):])
            files.append(cur)
            hunk = None
        elif line.startswith("--- "):
            nxt = lines[i] if i < len(lines) else ""
            if nxt.startswith("+++ "):
                old_p, new_p = _clean_path(line[4:]), _clean_path(nxt[4:])
                if cur is None or cur.hunks:             # plain unified diff (or a second file without a git header)
                    cur = FileDiff()
                    files.append(cur)
                if cur.status != "renamed":
                    cur.old_path, cur.new_path = old_p, new_p
                    cur.status = "added" if old_p is None else "deleted" if new_p is None else "modified"
                else:
                    cur.old_path, cur.new_path = old_p or cur.old_path, new_p or cur.new_path
                hunk = None
                i += 1
        elif cur is not None and line.startswith("rename from "):
            cur.status = "renamed"
            cur.old_path = line[len("rename from "):]
        elif cur is not None and line.startswith("rename to "):
            cur.status = "renamed"
            cur.new_path = line[len("rename to "):]
        elif cur is not None and line.startswith("new file mode"):
            cur.status = "added"
        elif cur is not None and line.startswith("deleted file mode"):
            cur.status = "deleted"
        elif cur is not None and (line.startswith("Binary files ") or line.startswith("GIT binary patch")):
            cur.is_binary = True
        else:
            m = HUNK_RE.match(line)
            if m and cur is not None:
                os_, ol, ns, nl, hdr = m.groups()
                hunk = Hunk(int(os_), int(ol) if ol is not None else 1, int(ns), int(nl) if nl is not None else 1, hdr)
                cur.hunks.append(hunk)
                old_left, new_left, old_no, new_no = hunk.old_len, hunk.new_len, hunk.old_start, hunk.new_start
    for f in files:                                       # a binary "new file" has /dev/null on one side
        if f.status == "added":
            f.old_path = None
        if f.status == "deleted":
            f.new_path = None
    return files
