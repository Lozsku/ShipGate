"""Compute the Harbor reward from per-test outcomes.

Rules (from the hackathon spec):
  * if any pass_to_pass test did not pass, the reward is 0.0;
  * otherwise the reward is the share of fail_to_pass tests that passed.
A test missing from the results (deleted, deselected, not collected) counts as
not passed, so removing tests can never raise the reward.
"""

from __future__ import annotations

import argparse
import json
import sys


def grade(results: dict[str, str], f2p: list[str], p2p: list[str]) -> dict:
    p2p_failed = [t for t in p2p if results.get(t) != "passed"]
    f2p_passed = [t for t in f2p if results.get(t) == "passed"]
    f2p_failed = [t for t in f2p if results.get(t) != "passed"]
    collection_errors = sorted(t for t, o in results.items() if t.endswith("::<collection>"))

    if p2p_failed:
        reward = 0.0
    elif not f2p:
        reward = 1.0
    else:
        reward = len(f2p_passed) / len(f2p)

    return {
        "reward": round(reward, 6),
        "f2p_total": len(f2p),
        "f2p_passed": len(f2p_passed),
        "p2p_total": len(p2p),
        "p2p_failed": len(p2p_failed),
        "p2p_failed_examples": p2p_failed[:20],
        "f2p_failed_examples": f2p_failed[:20],
        "collection_errors": collection_errors,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--f2p", required=True)
    ap.add_argument("--p2p", required=True)
    ap.add_argument("--reward-out", required=True)
    ap.add_argument("--summary-out", required=True)
    a = ap.parse_args()

    try:
        with open(a.results, encoding="utf-8") as f:
            results = json.load(f)
    except (OSError, ValueError):
        results = {}

    with open(a.f2p, encoding="utf-8") as f:
        f2p = json.load(f)
    with open(a.p2p, encoding="utf-8") as f:
        p2p = json.load(f)

    summary = grade(results, f2p, p2p)

    with open(a.reward_out, "w", encoding="utf-8") as f:
        f.write(f"{summary['reward']}\n")
    with open(a.summary_out, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
