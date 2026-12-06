"""Stage 1, prepare: clone the repository, pin the base commit, build the
environment image and record the baseline test results."""

from __future__ import annotations

import tempfile
from pathlib import Path

from . import docker
from .config import RUNTIME, image_tag
from .util import log, read_json, run, write_json


def clone(cfg: dict) -> Path:
    paths = cfg["_paths"]
    repo = cfg["repo"]
    dest = paths.repo
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        log(f"cloning {repo['url']}")
        run(["git", "clone", "-q", repo["url"], str(dest)], timeout=900)
    run(["git", "fetch", "-q", "--tags", "origin"], cwd=dest, timeout=900)
    resolved = run(["git", "rev-parse", f"{repo['base_ref']}^{{commit}}"], cwd=dest).stdout.strip()
    if resolved != repo["base_commit"]:
        raise SystemExit(
            f"{repo['base_ref']} resolves to {resolved}, expected {repo['base_commit']}"
        )
    run(["git", "checkout", "-q", "--detach", repo["base_commit"]], cwd=dest)
    log(f"repository pinned at {repo['base_ref']} = {resolved}")
    return dest


def run_suite(cfg: dict, image: str, *, patch: Path | None = None,
              feature_tests: list[Path] | None = None, only: list[str] | None = None,
              extra_args: str = "") -> tuple[dict[str, str], str]:
    """Run tests in the base image, optionally with a patch and new tests.

    Returns (outcome per node id, combined log)."""
    test_dir = cfg["repo"]["test_dir"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "feature").mkdir()
        for f in feature_tests or []:
            (tmp / "feature" / f.name).write_text(f.read_text())
        if patch is not None:
            (tmp / "solution.patch").write_text(patch.read_text())
        targets = " ".join(only) if only else test_dir
        script = f"""
set -e
cd /app
{'git apply --whitespace=nowarn /in/solution.patch' if patch is not None else ''}
cp /in/feature/*.py {test_dir}/ 2>/dev/null || true
set +e
export PYTHONPATH=/tf TF_REPORT=/in/results.json
{cfg['environment']['test_command']} -p tf_report {extra_args} {targets} > /in/pytest.log 2>&1
echo "exit=$?" >> /in/pytest.log
"""
        code, out = docker.run_script(image, script, {tmp: "/in", RUNTIME: "/tf"})
        logtext = out + ((tmp / "pytest.log").read_text() if (tmp / "pytest.log").exists() else "")
        results = read_json(tmp / "results.json") if (tmp / "results.json").exists() else {}
        if code != 0 and not results:
            raise RuntimeError(f"test run crashed:\n{logtext[-3000:]}")
        return results, logtext


def prepare(cfg: dict, rebuild: bool = False) -> dict:
    paths = cfg["_paths"]
    clone(cfg)
    tag = image_tag(cfg)
    if rebuild or not docker.image_exists(tag):
        docker.build_image(cfg, tag)
    log("running the existing test suite at the base commit")
    results, logtext = run_suite(cfg, tag)
    passed = sorted(k for k, v in results.items() if v == "passed")
    bad = sorted(k for k, v in results.items() if v in ("failed", "error"))
    baseline = {
        "base_commit": cfg["repo"]["base_commit"],
        "image": tag,
        "counts": {o: sum(v == o for v in results.values()) for o in sorted(set(results.values()))},
        "passed": passed,
        "failing": bad,
    }
    write_json(paths.work / "baseline.json", baseline)
    (paths.work / "baseline.log").write_text(logtext)
    if bad:
        raise SystemExit(f"{len(bad)} existing tests fail at the base commit, pick another commit: {bad[:5]}")
    log(f"baseline ok: {baseline['counts']}")
    return baseline
