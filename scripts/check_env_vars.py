"""Check render.yaml against the settings the app really reads and the docs.

  - every env var in render.yaml is a setting in prreview/web/config.py (ENV_VARS) and is mentioned in docs/DEPLOY.md
  - every setting in ENV_VARS is mentioned in docs/DEPLOY.md
  - secrets are declared with sync: false and carry no value; no value in the file looks like a real secret
    python scripts/check_env_vars.py [--render render.yaml]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from prreview.web.config import ENV_VARS  # noqa: E402
from scripts.secret_scan import PATTERNS  # noqa: E402


def check(render: Path, deploy_doc: Path) -> list[str]:
    problems: list[str] = []
    doc = deploy_doc.read_text()
    data = yaml.safe_load(render.read_text())
    seen: set[str] = set()
    for svc in data.get("services", []):
        for e in svc.get("envVars", []):
            key = e.get("key", "")
            if key in seen:
                problems.append(f"{key}: declared twice")
            seen.add(key)
            if key not in ENV_VARS:
                problems.append(f"{key}: in render.yaml but not a setting in prreview/web/config.py")
                continue
            if key not in doc:
                problems.append(f"{key}: not documented in docs/DEPLOY.md")
            value = e.get("value")
            if ENV_VARS[key][1] and (value is not None or e.get("sync") is not False):
                problems.append(f"{key}: a secret must be declared with sync: false and no value")
            if e.get("sync") is False and value is not None:
                problems.append(f"{key}: sync: false must not carry a value")
            if value is not None and any(rx.search(f'{key}: "{value}"') or rx.search(str(value)) for rx in PATTERNS.values()):
                problems.append(f"{key}: the value looks like a real secret")
    for name in ENV_VARS:
        if name not in doc:
            problems.append(f"{name}: a setting in config.py that docs/DEPLOY.md does not mention")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--render", default=str(ROOT / "render.yaml"))
    ap.add_argument("--doc", default=str(ROOT / "docs" / "DEPLOY.md"))
    a = ap.parse_args(argv)
    problems = check(Path(a.render), Path(a.doc))
    for p in problems:
        print(f"  problem: {p}")
    print(f"env var check: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
