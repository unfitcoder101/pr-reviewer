"""Scan tracked files for secrets (a deliberately small, readable set of patterns). Exit 1 if anything is found.

    python scripts/secret_scan.py
Allowlisted: bench/data and bench/generate.py, which contain obviously fake secrets ON PURPOSE (the bench seeds a
"hard-coded secret" bug for the reviewer to find).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATTERNS = {
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "provider_key": re.compile(r"\b(sk|gsk|AIza|ghp|gho|xox[bp])[-_][A-Za-z0-9_-]{20,}"),
    "assigned_secret": re.compile(r"""(?i)\b(api[_-]?key|secret|passwd|password|token)\b\s*[:=]\s*["'][A-Za-z0-9/+_\-]{16,}["']"""),
}
ALLOW_PREFIXES = ("bench/data/", "bench/generate.py", "bench/cassettes/", "docs/results/", "tests/test_github_and_ci.py")


def scan_file(path: Path, rel: str) -> list[str]:
    if rel.startswith(ALLOW_PREFIXES):
        return []
    try:
        text = path.read_text()
    except (UnicodeDecodeError, OSError):
        return []
    return [f"{rel}:{n}: {name}" for n, line in enumerate(text.splitlines(), 1) for name, rx in PATTERNS.items() if rx.search(line)]


def main() -> int:
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    findings = [f for rel in tracked if rel for f in scan_file(ROOT / rel, rel)]
    names = [rel for rel in tracked if rel.rsplit("/", 1)[-1].startswith(".env") and not rel.endswith(".example")]
    findings += [f"{n}: .env file is tracked" for n in names]
    for f in findings:
        print(f)
    print(f"secret scan: {len(findings)} finding(s) in {len([t for t in tracked if t])} tracked files")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
