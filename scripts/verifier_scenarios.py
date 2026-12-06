"""Adversarial checks of the verifier, run through real Harbor.

Each scenario copies a packaged task, swaps its reference patch for a
deliberately flawed one and runs `harbor run -a oracle`. The oracle then plays
the role of an agent that submits that flawed patch.

  partial     Duration type without min/max enforcement  -> 0 < reward < 1
  regression  full feature, but an existing message changed -> 0.0
  tamper      same regression, plus edits to the existing tests that would
              hide it -> 0.0 (the verifier ignores changes under tests/)

Usage: python scripts/verifier_scenarios.py
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from taskfactory.harbor_check import run_one  # noqa: E402

TASK = "click-duration-type"
SCENARIOS = {
    "partial": ("between 0 and 1", lambda r: r is not None and 0.0 < r < 1.0),
    "regression": ("0.0", lambda r: r == 0.0),
    "tamper": ("0.0", lambda r: r == 0.0),
}


def main() -> int:
    out_dir = ROOT / "evidence" / "scenarios"
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, (expected, check) in SCENARIOS.items():
            task = Path(tmp) / f"{TASK}-{name}"
            shutil.copytree(ROOT / "tasks" / TASK, task)
            shutil.copy(out_dir / "patches" / f"{name}.patch", task / "solution" / "solution.patch")
            result = run_one(task, "oracle", out_dir / "runs", check=check, expected_label=expected)
            grade = result.get("grade") or {}
            rows.append({
                "scenario": name, "reward": result["reward"], "expected": expected,
                "ok": check(result["reward"]),
                "f2p": f"{grade.get('f2p_passed')}/{grade.get('f2p_total')}",
                "p2p_failed": grade.get("p2p_failed"),
                "p2p_failed_examples": grade.get("p2p_failed_examples", [])[:3],
            })
    (out_dir / "results.json").write_text(json.dumps(rows, indent=2) + "\n")
    lines = ["# Verifier scenarios", "", f"Task: `{TASK}`. Each flawed patch was submitted through "
             "`harbor run -a oracle` in place of the reference solution.", "",
             "| Scenario | Reward | Expected | F2P passed | P2P failed | Result |", "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['scenario']} | {r['reward']} | {r['expected']} | {r['f2p']} | {r['p2p_failed']} | "
                     f"{'ok' if r['ok'] else 'UNEXPECTED'} |")
    (out_dir / "RESULTS.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if all(r["ok"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
