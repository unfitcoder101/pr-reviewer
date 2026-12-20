"""Reference answer for exercise 1 (try the exercise first)."""
import re

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_added_lines(diff_text: str) -> dict[str, dict[int, str]]:
    out: dict[str, dict[int, str]] = {}
    lines = diff_text.replace("\r\n", "\n").split("\n")
    path = None
    i = 0
    old_left = new_left = new_no = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if old_left > 0 or new_left > 0:                       # inside a hunk: trust the declared lengths
            if line.startswith("\\"):
                continue
            tag, body = (line[:1], line[1:]) if line else (" ", "")
            if tag == "+":
                out.setdefault(path or "", {})[new_no] = body
                new_no += 1
                new_left -= 1
            elif tag == "-":
                old_left -= 1
            else:
                new_no += 1
                old_left -= 1
                new_left -= 1
            continue
        if line.startswith("+++ "):
            p = line[4:].split("\t")[0]
            path = None if p == "/dev/null" else p[2:] if p.startswith("b/") else p
        elif line.startswith("--- ") and not (i < len(lines) and lines[i].startswith("+++ ")):
            continue
        else:
            m = HUNK.match(line)
            if m:
                old_left = int(m.group(2)) if m.group(2) is not None else 1
                new_left = int(m.group(4)) if m.group(4) is not None else 1
                new_no = int(m.group(3))
    return {p: v for p, v in out.items() if v}
