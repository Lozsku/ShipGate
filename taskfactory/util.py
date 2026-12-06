from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

_T0 = time.time()


def log(msg: str) -> None:
    print(f"[{time.time() - _T0:7.1f}s] {msg}", flush=True)


def run(cmd: list[str], *, cwd: Path | None = None, check: bool = True, capture: bool = True,
        timeout: float | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
    full_env = None if env is None else {**os.environ, **env}
    proc = subprocess.run(cmd, cwd=cwd, text=True, capture_output=capture, timeout=timeout, env=full_env)
    if check and proc.returncode != 0:
        sys.stderr.write((proc.stdout or "")[-4000:] + (proc.stderr or "")[-4000:])
        raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(cmd)}")
    return proc


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))
