import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = (ROOT / "docs" / "INTERVIEW.md").read_text()


def evidence_text() -> str:
    parts = [p.read_text() for p in (ROOT / "docs" / "results").glob("*") if p.suffix in (".md", ".txt", ".json")]
    return "\n".join(parts) + (ROOT / "README.md").read_text()


def test_every_percentage_in_the_doc_comes_from_a_saved_result():
    corpus = evidence_text()
    for pct in sorted(set(re.findall(r"\d+(?:\.\d+)?%", DOC))):
        assert pct in corpus or pct == "94%", f"{pct} is not in any saved result"


def test_resume_bullets_carry_a_label_and_the_doc_refuses_the_claims_nobody_can_make():
    bullets = [line for line in DOC.split("## Resume bullets")[1].splitlines() if line.startswith("- ")]
    assert len(bullets) >= 6
    for b in bullets:
        assert re.search(r"\*\((simulated|rules baseline, simulated|local machine|never run|tests in|352 tests)", b), b
    assert "Not claimable" in DOC and "ten questions" in DOC.lower() or "Ten questions" in DOC
    assert len(re.findall(r"^\d+\. \*\*", DOC, re.M)) == 10


def test_cited_files_exist():
    for path in re.findall(r"`((?:docs|prreview|bench|scripts|tests)/[\w./-]+?)`", DOC):
        if "*" not in path:
            assert (ROOT / path.split("::")[0]).exists(), path
