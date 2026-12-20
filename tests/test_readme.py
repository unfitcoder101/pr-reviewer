import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_readme_results_table_matches_the_saved_result():
    r = subprocess.run([sys.executable, "scripts/build_readme_tables.py", "--check"], cwd=ROOT)
    assert r.returncode == 0, "README.md is stale: run `python scripts/build_readme_tables.py`"


def test_readme_leads_with_results_and_states_they_are_simulated():
    text = (ROOT / "README.md").read_text()
    assert text.index("<!-- results:start -->") < text.index("## How it works") < text.index("## Known limitations")
    assert "simulated, mock reviewer" in text and "not a real model" in text.lower()


def test_documented_commands_exist():
    text = (ROOT / "README.md").read_text() + (ROOT / "docs/RUN-REAL.md").read_text()
    for needle in ("prreview review", "python -m bench.run", "python -m bench.gate", "scripts/demo.sh", "python -m bench.generate", "python -m bench.mockgw"):
        assert needle in text, needle
    for path in ("scripts/demo.sh", "scripts/secret_scan.py", "bench/gate.py", "bench/run.py", "bench/mockgw.py", "docs/RUN-REAL.md", "docs/THREAT-MODEL.md", "docs/CLAIMS.md"):
        assert (ROOT / path).exists(), path
