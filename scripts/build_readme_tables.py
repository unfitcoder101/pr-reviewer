"""Fill the generated tables in README.md from the saved bench result (nothing is typed by hand).

    python scripts/build_readme_tables.py          # rewrite README.md
    python scripts/build_readme_tables.py --check  # exit 1 if README.md is out of date (a test runs this)
Markers: <!-- results:start --> ... <!-- results:end -->, <!-- quality:start --> ... <!-- quality:end --> and <!-- rules:start --> ... <!-- rules:end -->
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START, END = "<!-- results:start -->", "<!-- results:end -->"
QSTART, QEND = "<!-- quality:start -->", "<!-- quality:end -->"
RSTART, REND = "<!-- rules:start -->", "<!-- rules:end -->"
NAMES = {"quiet": "quiet (default)", "verbose": "verbose", "quiet_no_filter": "quiet, evidence check OFF", "quiet_with_evidence": "quiet + test evidence"}


def pct(m: dict) -> str:
    return f"{m['value'] * 100:.1f}% ({m['lo'] * 100:.1f}-{m['hi'] * 100:.1f})"


def table() -> str:
    d = json.loads((ROOT / "docs/results/bench-mock.json").read_text())
    meta, s = d["meta"], d["summary"]
    L = ["| configuration | bug found | verdict correct | comments per clean PR | comments that are right | clean PRs wrongly blocked |", "|---|---|---|---|---|---|"]
    for k, name in NAMES.items():
        c = s[k]
        cpc = c["comments_per_clean_pr"]
        L.append(f"| {name} | {pct(c['bug_found_rate'])} | {pct(c['verdict_accuracy'])} | {cpc['value']:.2f} ({cpc['lo']:.2f}-{cpc['hi']:.2f}) | {pct(c['precision'])} | {pct(c['false_block_rate'])} |")
    L += ["", "Same PRs, paired (second minus first, 95% interval over PRs, sign-flip permutation p):", "",
          "| comparison | metric | difference | 95% interval | p |", "|---|---|---|---|---|"]
    for c in d["paired"]:
        if c["metric"] not in ("bug_found_rate", "comments_per_clean_pr", "precision", "false_block_rate"):
            continue
        scale, unit = (1, "") if c["metric"] == "comments_per_clean_pr" else (100, " pts")
        L.append(f"| {NAMES[c['a']].split(' (')[0]} to {NAMES[c['b']]} | {c['metric'].replace('_', ' ')} | {c['diff'] * scale:+.2f}{unit} | {c['lo'] * scale:+.2f} to {c['hi'] * scale:+.2f} | {'<0.001' if c['p'] < 0.001 else format(c['p'], '.3f')} |")
    L += ["", f"*{meta['label']}. {meta['n_prs']} synthetic PRs ({meta['n_bug']} with one seeded bug, {meta['n_clean']} clean) x {meta['seeds']} seeds, git `{meta['git_sha']}`. "
          "Generated from `docs/results/bench-mock.json` by `scripts/build_readme_tables.py`. Intervals resample whole PRs. "
          "The mock reviewer's behaviour is an assumption (see the result file), so these numbers test the mechanism, not any real model.*"]
    return "\n".join(L)


def quality_table() -> str:
    d = json.loads((ROOT / "docs/results/quality-mock.json").read_text())
    meta, q = d["meta"], d["quality"]

    def cell(c: dict) -> str:
        return "n/a (no comments)" if c["value"] is None else f"{c['value'] * 100:.1f}% ({c['lo'] * 100:.0f}-{c['hi'] * 100:.0f})"
    L = ["| bug category | PRs | recall | precision of its comments |", "|---|---|---|---|"]
    for k, c in q["by_category"].items():
        L.append(f"| {k} | {c['n_prs']} | {cell(c['recall'])} | {cell(c['precision'])} |")
    o, cl = q["overall"], q["clean"]
    L += [f"| all PRs | {meta_n(d)} | {cell(o['recall'])} | {cell(o['precision'])} (includes comments on clean PRs) |", "",
          f"False-alarm rate on the {cl['n_prs']} clean PRs (share of runs with at least one comment): **{cell(cl['false_alarm_rate'])}**.", "",
          f"*{meta['label']}. `quiet` configuration, {meta['seeds']} seeds, git `{meta['git_sha']}`, 95% bootstrap intervals over PRs (3 PRs per category: wide on purpose). "
          "Generated from `docs/results/quality-mock.json` by `scripts/build_readme_tables.py`.*"]
    return "\n".join(L)


def rules_table() -> str:
    d = json.loads((ROOT / "docs/results/bench-rules.json").read_text())
    meta, q = d["meta"], d["quality"]
    c = d["summary"]["quiet"]

    def cell(m: dict) -> str:
        return "n/a" if m["value"] is None else f"{m['value'] * 100:.1f}% ({m['lo'] * 100:.0f}-{m['hi'] * 100:.0f})"
    L = ["| reviewer | bug found | clean PRs with a comment | comments that are right | clean PRs wrongly blocked |", "|---|---|---|---|---|",
         f"| rules baseline, simulated | {cell(c['bug_found_rate'])} | {cell(q['clean']['false_alarm_rate'])} | {cell(c['precision'])} | {cell(c['false_block_rate'])} |", "",
         "| bug category | PRs | recall |", "|---|---|---|"]
    for k, m in q["by_category"].items():
        L.append(f"| {k} | {m['n_prs']} | {cell(m['recall'])} |")
    L += ["", f"*{meta['label']}. No model: seven fixed regular-expression rules on added lines. {meta['n_prs']} synthetic PRs, git `{meta['git_sha']}`, `quiet` configuration, 95% bootstrap intervals over PRs. "
          "The rules and the PRs were written by the same author, so the three kinds the rules target are found by construction; the other five are not looked for at all. "
          "Generated from `docs/results/bench-rules.json` by `scripts/build_readme_tables.py`.*"]
    return "\n".join(L)


def meta_n(d: dict) -> int:
    return int(d["quality"]["clean"]["n_prs"] + sum(c["n_prs"] for c in d["quality"]["by_category"].values()))


def render(text: str) -> str:
    a, b = text.index(START) + len(START), text.index(END)
    text = text[:a] + "\n" + table() + "\n" + text[b:]
    a, b = text.index(QSTART) + len(QSTART), text.index(QEND)
    text = text[:a] + "\n" + quality_table() + "\n" + text[b:]
    a, b = text.index(RSTART) + len(RSTART), text.index(REND)
    return text[:a] + "\n" + rules_table() + "\n" + text[b:]


def main() -> int:
    path = ROOT / "README.md"
    cur = path.read_text()
    new = render(cur)
    if "--check" in sys.argv:
        return 0 if new == cur else 1
    path.write_text(new)
    print("README.md updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
