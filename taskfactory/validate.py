"""Stage 5, validate: prove that a generated task is sound before packaging.

For each candidate (instruction + reference patch + feature tests):
  1. the patch applies with `git apply` and only touches the source directory;
  2. feature tests run on the untouched repository: these must fail;
  3. full suite runs with the patch and feature tests: nothing that passed at the
     base commit may break, and every feature test must pass;
  4. fail_to_pass = feature tests that fail before and pass after;
     pass_to_pass = existing tests passing at baseline plus any feature test
     that passes both before and after (regression guards);
  5. the feature tests are re-run several times on the patch (flakiness);
  6. mutation testing: deliberately broken variants of the reference solution
     must be caught by the feature tests;
  7. the instruction is linted (does not leak test names, is self-contained).
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path

from . import docker
from .analyze import regions_for_lines
from .config import RUNTIME, image_tag
from .repo import run_suite
from .util import log, read_json, run, write_json


def added_lines(patch_text: str) -> dict[str, list[int]]:
    """New-side line numbers added by a unified diff, per file."""
    out: dict[str, list[int]] = {}
    current = None
    new_line = 0
    for line in patch_text.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            current = None if path == "/dev/null" else re.sub(r"^b/", "", path)
            if current:
                out.setdefault(current, [])
        elif line.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
            new_line = int(m.group(1)) if m else 0
        elif current is None or line.startswith("--- "):
            continue
        elif line.startswith("+"):
            out[current].append(new_line)
            new_line += 1
        elif line.startswith("-"):
            pass
        elif line.startswith("\\"):
            pass
        else:
            new_line += 1
    return {k: v for k, v in out.items() if v}


def patched_checkout(cfg: dict, patch: Path):
    """Context manager-ish helper: returns a temp dir with the patch applied."""
    tmp = Path(tempfile.mkdtemp(prefix="tf-wt-"))
    repo = cfg["_paths"].repo
    run(["git", "worktree", "add", "-q", "--detach", str(tmp / "wt"), cfg["repo"]["base_commit"]], cwd=repo)
    wt = tmp / "wt"
    proc = run(["git", "apply", "--whitespace=nowarn", str(patch.resolve())], cwd=wt, check=False)
    return tmp, wt, proc


def drop_checkout(cfg: dict, tmp: Path) -> None:
    run(["git", "worktree", "remove", "--force", str(tmp / "wt")], cwd=cfg["_paths"].repo, check=False)
    shutil.rmtree(tmp, ignore_errors=True)


def lint_instruction(text: str, test_files: list[str]) -> list[str]:
    problems = []
    if len(text) < 800:
        problems.append("instruction is shorter than 800 characters")
    for name in test_files:
        stem = Path(name).stem
        if stem in text:
            problems.append(f"instruction mentions the hidden test module {stem!r}")
    if re.search(r"fail_to_pass|pass_to_pass|test\.sh|/tests/", text):
        problems.append("instruction mentions grading internals")
    if "/app" not in text:
        problems.append("instruction does not say where the repository is (/app)")
    return problems


def mutation_test(cfg: dict, image: str, patch: Path, tests: list[Path], targets: dict[str, list[int]]) -> dict:
    test_dir = cfg["repo"]["test_dir"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "feature").mkdir()
        for t in tests:
            shutil.copy(t, tmp / "feature" / t.name)
        shutil.copy(patch, tmp / "solution.patch")
        write_json(tmp / "mutation.json", {
            "targets": {k: v for k, v in targets.items() if k.endswith(".py")},
            "test_files": [f"{test_dir}/{t.name}" for t in tests],
            "test_command": cfg["environment"]["test_command"],
            "max_mutants": cfg["validation"]["max_mutants_per_task"],
            "out": "/in/mutation_result.json",
        })
        script = f"""
set -e
cd /app
git apply --whitespace=nowarn /in/solution.patch
cp /in/feature/*.py {test_dir}/
python3 /tf/mutation_runner.py /in/mutation.json > /in/mutation.log 2>&1
"""
        code, out = docker.run_script(image, script, {tmp: "/in", RUNTIME: "/tf"}, timeout=3600)
        logtext = (tmp / "mutation.log").read_text() if (tmp / "mutation.log").exists() else out
        if not (tmp / "mutation_result.json").exists():
            return {"score": 0.0, "error": logtext[-2000:]}
        result = read_json(tmp / "mutation_result.json")
        result["log_tail"] = logtext[-1500:]
        return result


def validate_candidate(cfg: dict, cand_dir: Path, baseline: dict, *, with_mutation: bool = True) -> dict:
    image = image_tag(cfg)
    patch = cand_dir / "solution.patch"
    tests = sorted((cand_dir / "tests").glob("test_*.py"))
    instruction = (cand_dir / "instruction.md").read_text()
    test_dir = cfg["repo"]["test_dir"]
    errors: list[str] = []
    report: dict = {"slug": cand_dir.name}

    # 1. patch hygiene
    patch_text = patch.read_text()
    touched = added_lines(patch_text)
    files = sorted(set(re.findall(r"^\+\+\+ b/(\S+)", patch_text, re.M)))
    report["patch_files"] = files
    outside = [f for f in files if not f.startswith(cfg["repo"]["source_dir"])]
    if outside:
        errors.append(f"patch touches files outside {cfg['repo']['source_dir']}: {outside}")
    tmp, wt, applied = patched_checkout(cfg, patch)
    try:
        if applied.returncode != 0:
            errors.append(f"patch does not apply: {applied.stderr.strip()[:500]}")
            report["errors"] = errors
            report["ok"] = False
            return report
        regions = set()
        for f, lines in touched.items():
            if f.endswith(".py") and (wt / f).exists():
                regions |= {f"{f}:{r}" for r in regions_for_lines(wt / f, set(lines))}
        report["regions"] = sorted(regions)
    finally:
        drop_checkout(cfg, tmp)
    report["lines_added"] = sum(len(v) for v in touched.values())
    if not tests:
        errors.append("no feature tests")

    # 2. feature tests on the base commit
    feature_targets = [f"{test_dir}/{t.name}" for t in tests]
    before, _ = run_suite(cfg, image, feature_tests=tests, only=feature_targets)
    # 3. full suite with the patch
    after, after_log = run_suite(cfg, image, patch=patch, feature_tests=tests)
    (cand_dir / "oracle_suite.log").write_text(after_log[-20000:])

    feature_ids = sorted(k for k in after if any(k.startswith(t + "::") for t in feature_targets))
    collection_errors = sorted(k for k, v in before.items() if k.endswith("::<collection>"))
    regressions = sorted(t for t in baseline["passed"] if after.get(t) != "passed")
    failing_after = sorted(t for t in feature_ids if after.get(t) != "passed")
    f2p = sorted(t for t in feature_ids if before.get(t) != "passed" and after.get(t) == "passed")
    guards = sorted(t for t in feature_ids if before.get(t) == "passed" and after.get(t) == "passed")
    p2p = sorted(set(baseline["passed"]) | set(guards))

    if regressions:
        errors.append(f"reference patch breaks {len(regressions)} existing tests, e.g. {regressions[:5]}")
    if failing_after:
        errors.append(f"{len(failing_after)} feature tests fail with the reference patch, e.g. {failing_after[:5]}")
    if len(f2p) < 5:
        errors.append(f"only {len(f2p)} fail_to_pass tests (need at least 5)")
    if collection_errors:
        report["note_collection_errors_on_base"] = collection_errors

    report.update({
        "fail_to_pass": f2p,
        "pass_to_pass_new_guards": guards,
        "pass_to_pass_count": len(p2p),
        "feature_tests_total": len(feature_ids),
    })

    # 5. flakiness
    flaky = []
    for i in range(cfg["validation"]["flaky_reruns"]):
        again, _ = run_suite(cfg, image, patch=patch, feature_tests=tests, only=feature_targets)
        diff = sorted(t for t in feature_ids if again.get(t) != after.get(t))
        if diff:
            flaky.extend(diff)
    report["flaky"] = sorted(set(flaky))
    if flaky:
        errors.append(f"flaky feature tests: {sorted(set(flaky))[:5]}")

    # 6. mutation testing
    if with_mutation and not errors:
        mut = mutation_test(cfg, image, patch, tests, touched)
        report["mutation"] = {k: v for k, v in mut.items() if k != "mutants"}
        (cand_dir / "mutation.json").write_text(json.dumps(mut, indent=2))
        if mut.get("score", 0.0) < cfg["validation"]["min_mutation_score"]:
            survivors = [m["mutation"] for m in mut.get("mutants", []) if m["status"] == "survived"]
            errors.append(
                f"mutation score {mut.get('score')} below {cfg['validation']['min_mutation_score']}; "
                f"surviving mutants: {survivors[:10]}"
            )

    # 7. instruction lint
    errors += lint_instruction(instruction, [t.name for t in tests])

    report["errors"] = errors
    report["ok"] = not errors
    write_json(cand_dir / "validation.json", report)
    write_json(cand_dir / "fail_to_pass.json", f2p)
    write_json(cand_dir / "pass_to_pass.json", p2p)
    status = "PASS" if report["ok"] else "FAIL"
    log(f"  [{status}] {cand_dir.name}: f2p={len(f2p)} p2p={len(p2p)} "
        f"mutation={report.get('mutation', {}).get('score')} errors={len(errors)}")
    for e in errors:
        log(f"      - {e}")
    return report
