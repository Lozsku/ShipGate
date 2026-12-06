"""Stage 7, harbor: run the official validation matrix on every task.

  harbor lint <task>
  harbor run -p <task> -a nop    -k 1 -o <out> --no-delete -y   expect 0.0
  harbor run -p <task> -a oracle -k 1 -o <out> --no-delete -y   expect 1.0

Results and the verifier logs of every trial are copied to evidence/harbor/.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from pathlib import Path

from .docker import sandbox_overlay
from .util import log, read_json, run, write_json

EXPECTED = {"nop": 0.0, "oracle": 1.0}


def _harbor() -> str:
    exe = shutil.which("harbor")
    if not exe:
        raise SystemExit('harbor CLI not found; install it with: pip install "harbor==0.25.*"')
    return exe


def _stage_task(task_dir: Path, tmp: Path) -> Path:
    """Copy the task; apply the sandbox overlay only if it is configured."""
    staged = tmp / task_dir.name
    shutil.copytree(task_dir, staged)
    env = staged / "environment"
    (env / "Dockerfile").write_text(sandbox_overlay((env / "Dockerfile").read_text(), env))
    return staged


def _trial_dir(out_dir: Path) -> Path | None:
    for p in sorted(out_dir.rglob("verifier")):
        if p.is_dir():
            return p.parent
    return None


def run_one(task_dir: Path, agent: str, evidence_dir: Path, check=None, expected_label=None) -> dict:
    """Run one Harbor trial. `check` and `expected_label` override the nop/oracle expectation."""
    harbor = _harbor()
    with tempfile.TemporaryDirectory(prefix="tf-harbor-") as tmp:
        tmp = Path(tmp)
        staged = _stage_task(task_dir, tmp) if os.environ.get("TASKFACTORY_SANDBOX_CA") else task_dir
        out = tmp / f"out-{agent}"
        cmd = [harbor, "run", "-p", str(staged), "-a", agent, "-k", "1", "-o", str(out), "--no-delete", "-y"]
        t0 = time.time()
        proc = run(cmd, check=False, timeout=3600)
        seconds = round(time.time() - t0, 1)
        dest = evidence_dir / task_dir.name / agent
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        (dest / "harbor_stdout.txt").write_text((proc.stdout or "") + (proc.stderr or ""))
        reward = None
        grade = None
        trial = _trial_dir(out)
        if trial is not None:
            for name in ("reward.txt", "grade.json", "test-stdout.txt", "apply.log"):
                src = trial / "verifier" / name
                if src.exists():
                    shutil.copy(src, dest / name)
            for name in ("result.json", "trial.log"):
                if (trial / name).exists():
                    shutil.copy(trial / name, dest / name)
            if (trial / "verifier" / "reward.txt").exists():
                reward = float((trial / "verifier" / "reward.txt").read_text().strip())
            if (trial / "verifier" / "grade.json").exists():
                grade = read_json(trial / "verifier" / "grade.json")
    if check is None:
        ok = reward is not None and abs(reward - EXPECTED[agent]) < 1e-9
    else:
        ok = bool(check(reward))
    label = EXPECTED[agent] if expected_label is None else expected_label
    log(f"  harbor {agent:6} {task_dir.name}: reward={reward} expected={label} "
        f"{'OK' if ok else 'MISMATCH'} ({seconds}s)")
    return {"task": task_dir.name, "agent": agent, "reward": reward, "expected": label,
            "ok": ok, "seconds": seconds, "command": " ".join(cmd[1:]).replace(str(staged), f"tasks/{task_dir.name}"),
            "grade": grade}


def lint(task_dir: Path) -> dict:
    proc = run([_harbor(), "lint", str(task_dir)], check=False)
    text = ((proc.stdout or "") + (proc.stderr or "")).strip()
    return {"task": task_dir.name, "exit_code": proc.returncode, "output": text}


def check_all(cfg: dict) -> dict:
    paths = cfg["_paths"]
    evidence_dir = paths.evidence / "harbor"
    tasks = sorted(p for p in paths.tasks.iterdir() if (p / "task.toml").exists())
    lints = [lint(t) for t in tasks]
    for item in lints:
        log(f"  harbor lint {item['task']}: exit={item['exit_code']} {item['output'] or 'clean'}")
    runs = []
    for t in tasks:
        for agent in ("nop", "oracle"):
            runs.append(run_one(t, agent, evidence_dir))
    summary = {
        "harbor_version": run([_harbor(), "--version"], check=False).stdout.strip(),
        "all_ok": all(r["ok"] for r in runs) and all(item["exit_code"] == 0 for item in lints),
        "lint": lints,
        "runs": runs,
    }
    write_json(evidence_dir / "summary.json", summary)
    if not summary["all_ok"]:
        raise SystemExit("harbor validation matrix failed, see evidence/harbor/summary.json")
    return summary
