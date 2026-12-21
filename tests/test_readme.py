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


def test_quickstart_commands_and_sample_id_exist():
    import re

    from fastapi.testclient import TestClient

    from prreview.web.app import create_app
    from prreview.web.config import Settings
    text = (ROOT / "README.md").read_text()
    assert "## 60-second quickstart" in text and "python -m prreview.web" in text and "scripts/postdeploy_check.sh" in text
    sample = re.search(r'"sample_id": "([\w-]+)"', text).group(1)
    c = TestClient(create_app(Settings(max_diff_bytes=60_000)))
    assert sample in {s["id"] for s in c.get("/samples").json()["samples"]}
    assert c.post("/review", json={"sample_id": sample}).json()["findings"]


def test_readme_has_the_simulated_vs_real_table_and_a_mermaid_diagram_for_the_web_demo():
    text = (ROOT / "README.md").read_text()
    assert "## What is simulated and what is real" in text and text.count("```mermaid") >= 2
    assert "Never against a real provider" in text and "never run on GitHub" in text
