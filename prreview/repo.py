"""Read a local repository: the diff between two refs, and file contents at a ref (or in a directory)."""
from __future__ import annotations

import subprocess
from pathlib import Path


def _check_ref(ref: str) -> str:
    if not ref or ref.startswith("-") or "\x00" in ref or any(c.isspace() for c in ref):
        raise ValueError(f"invalid git ref: {ref!r}")     # a ref starting with '-' would be read by git as an option
    return ref


def git_diff(repo: str | Path, base: str, head: str) -> str:
    """What the PR would merge: changes on `head` since it left `base` (three-dot diff, renames detected)."""
    base, head = _check_ref(base), _check_ref(head)
    p = subprocess.run(["git", "diff", "--no-color", "--find-renames", f"{base}...{head}"], cwd=repo, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"git diff failed: {p.stderr.strip()[:200]}")
    return p.stdout


class GitRepo:
    """Files as they are at one ref (read with `git show`, the working tree is never touched)."""

    def __init__(self, path: str | Path, ref: str) -> None:
        self.path, self.ref = Path(path), _check_ref(ref)
        self._files: list[str] | None = None

    def read(self, path: str) -> str | None:
        p = subprocess.run(["git", "show", f"{self.ref}:{path}"], cwd=self.path, capture_output=True)
        return p.stdout.decode("utf-8", errors="replace") if p.returncode == 0 else None

    def files(self) -> list[str]:
        if self._files is None:
            p = subprocess.run(["git", "ls-tree", "-r", "--name-only", self.ref], cwd=self.path, capture_output=True, text=True)
            self._files = sorted(p.stdout.splitlines()) if p.returncode == 0 else []
        return self._files


class DirRepo:
    """A plain directory; paths that escape it are refused."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()

    def read(self, path: str) -> str | None:
        target = (self.root / path).resolve()
        if self.root not in target.parents or not target.is_file():
            return None
        return target.read_text(errors="replace")

    def files(self) -> list[str]:
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*.py") if ".git" not in p.parts)
