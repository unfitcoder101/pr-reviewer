"""Exercise 4: the metrics.

`rates(records)` -> {"bug_found_rate", "comments_per_clean_pr", "precision"}; each is None when its denominator is zero.
Each record is a dict: {"is_bug": bool, "found": bool, "n_comments": int, "n_match": int}
 * bug_found_rate: share of bug records with found == True
 * comments_per_clean_pr: mean n_comments over clean (is_bug == False) records
 * precision: total n_match / total n_comments over ALL records

`bootstrap_mean_ci(values, n=1000, seed=0)` -> (mean, low, high): resample `values` with replacement `n` times (random.Random(seed)),
take the mean of each resample, sort, return the 2.5th and 97.5th percentiles. Same seed, same answer.
"""
import os

if os.environ.get("EXERCISE_REFERENCE"):
    from exercises.reference.ref4 import bootstrap_mean_ci, rates  # noqa: F401
else:
    def rates(records: list) -> dict:
        raise NotImplementedError("write me")

    def bootstrap_mean_ci(values: list, n: int = 1000, seed: int = 0) -> tuple:
        raise NotImplementedError("write me")
