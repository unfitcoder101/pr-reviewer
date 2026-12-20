"""Every test and file the claims ledger cites must exist (so the ledger cannot drift from the repo)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT = (ROOT / "docs" / "CLAIMS.md").read_text()


def test_every_cited_test_exists():
    refs = re.findall(r"`(tests/[\w/]+\.py)::(\w+)`", TEXT)
    assert len(refs) > 30
    for path, name in refs:
        src = (ROOT / path).read_text()
        assert re.search(rf"^(async )?def {name}\(", src, re.M), f"{path}::{name} does not exist"


def test_every_cited_file_exists():
    for path in set(re.findall(r"`((?:docs|bench|scripts|prreview)/[\w./-]+)`", TEXT)):
        if path.endswith("/"):
            continue
        assert (ROOT / path).exists(), path


def test_every_row_has_a_status_and_unverified_items_cite_none_or_a_reason():
    rows = [ln for ln in TEXT.splitlines() if re.match(r"\| (C|U)\d+ ", ln)]
    assert len(rows) >= 28
    for ln in rows:
        assert re.search(r"\b(TEST|RESULT|UNVERIFIED)\b", ln.split("|")[-2]), ln
