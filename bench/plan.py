"""What a real run WOULD send, worked out locally from the bench PRs. Makes no call and needs no gateway settings.

    python -m bench.plan --limit 6 --seeds 1 [--price-in USD_PER_MILLION --price-out USD_PER_MILLION]

Counting: the real prompts are built exactly as a run builds them (plain and with test evidence) and measured as characters / 4, which is
only an estimate; real tokenizers differ, so the worst case adds a 25% margin on input. A call that does not return valid JSON is retried once
(the retry resends the prompt plus the earlier reply, at most MAX_TOKENS long, plus a short note). The worst case assumes EVERY call retries and
EVERY reply is as long as MAX_TOKENS. Prices are yours: this file knows none, so without --price-in/--price-out no cost is printed.
"""
from __future__ import annotations

import argparse
import sys

from bench.run import ROOT, load_bench
from prreview.context import DictRepo, build_context, est_tokens
from prreview.diffparse import parse_diff
from prreview.reviewer import RETRY_NOTE, build_messages

MAX_TOKENS = 1200               # GatewayBackend's default max_tokens per reply
MARGIN = 1.25


def plan(limit: int | None, seeds: int, price_in: float | None = None, price_out: float | None = None) -> dict:
    prs, _, evidence = load_bench(ROOT / "bench" / "data")
    prs = prs[:limit] if limit else prs
    prompt_tokens = 0
    for pr in prs:
        ctx = build_context(parse_diff(pr["diff"]), DictRepo(pr["files"]))
        for ev in (None, evidence[pr["id"]]["text"]):
            msgs = build_messages(ctx=ctx, title=pr["title"], body=pr["body"], evidence=ev)
            prompt_tokens += est_tokens(" ".join(m["content"] for m in msgs))
    calls = len(prs) * seeds * 2
    input_est = prompt_tokens * seeds
    retry_extra = calls * (MAX_TOKENS + est_tokens(RETRY_NOTE))
    in_max = int((input_est * 2 + retry_extra) * MARGIN)
    out_max = calls * 2 * MAX_TOKENS
    out: dict = {"prs": len(prs), "seeds": seeds, "calls": calls, "calls_max": calls * 2, "input_tokens_est": input_est, "input_tokens_max": in_max,
           "output_tokens_max": out_max, "cost_max_usd": None}
    if price_in is not None and price_out is not None:
        out["cost_max_usd"] = in_max * price_in / 1e6 + out_max * price_out / 1e6
    return out


def report(p: dict, price_in: float | None, price_out: float | None) -> str:
    L = ["DRY RUN: nothing was called, no gateway was contacted.",
         f"  planned requests : {p['calls']}  ({p['prs']} PRs x {p['seeds']} seed(s) x 2 prompts: plain and with test evidence)",
         f"  at most          : {p['calls_max']} requests if every reply needs the one allowed retry",
         f"  input tokens     : about {p['input_tokens_est']:,} (characters / 4, an estimate); worst case {p['input_tokens_max']:,} (all retried, +25% margin)",
         f"  output tokens    : at most {p['output_tokens_max']:,} ({MAX_TOKENS} per reply, all calls retried)"]
    if p["cost_max_usd"] is None:
        L.append("  maximum cost     : not computed, no prices given. Pass --price-in and --price-out (USD per million tokens, from your provider's price list).")
    else:
        L.append(f"  maximum cost     : ${p['cost_max_usd']:.4f} at ${price_in}/M input and ${price_out}/M output (worst case; the real cost is usually well below it)")
    L.append("  Check your gateway's own accounting for what was actually spent.")
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bench.plan")
    ap.add_argument("--limit", type=int, default=None), ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--price-in", type=float, default=None), ap.add_argument("--price-out", type=float, default=None)
    a = ap.parse_args(argv)
    if (a.price_in is None) != (a.price_out is None):
        print("error: give both --price-in and --price-out, or neither", file=sys.stderr)
        return 2
    print(report(plan(a.limit, a.seeds, a.price_in, a.price_out), a.price_in, a.price_out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
