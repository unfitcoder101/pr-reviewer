"""Reference answer for exercise 4 (try the exercise first)."""
import random


def rates(records: list) -> dict:
    bugs = [r for r in records if r["is_bug"]]
    clean = [r for r in records if not r["is_bug"]]
    total = sum(r["n_comments"] for r in records)
    return {"bug_found_rate": sum(r["found"] for r in bugs) / len(bugs) if bugs else None,
            "comments_per_clean_pr": sum(r["n_comments"] for r in clean) / len(clean) if clean else None,
            "precision": sum(r["n_match"] for r in records) / total if total else None}


def bootstrap_mean_ci(values: list, n: int = 1000, seed: int = 0) -> tuple:
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(n))
    return sum(values) / len(values), means[int(0.025 * (n - 1))], means[int(round(0.975 * (n - 1)))]
