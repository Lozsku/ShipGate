"""Stage 6, package: turn a validated candidate into a Harbor task directory.

Layout (Harbor 0.25.x):
  <task>/instruction.md            the only file the evaluated agent sees
  <task>/task.toml                 metadata incl. base_commit, licence, limits
  <task>/environment/Dockerfile    repo at the base commit, deps installed
  <task>/solution/solve.sh         oracle: git apply the reference patch
  <task>/solution/solution.patch
  <task>/tests/test.sh             verifier: run suite, compute reward
  <task>/tests/grade.py            reward rules
  <task>/tests/tf_report.py        pytest plugin, outcome per test id
  <task>/tests/fail_to_pass.json   SWE-bench style lists
  <task>/tests/pass_to_pass.json
  <task>/tests/feature/test_feature_*.py
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .config import RUNTIME
from .docker import render_dockerfile
from .util import log, read_json


def _toml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _toml_list(values: list[str]) -> str:
    return "[" + ", ".join(_toml_str(v) for v in values) + "]"


def render_task_toml(cfg: dict, feature: dict, report: dict) -> str:
    repo, task = cfg["repo"], cfg["task"]
    name = feature["slug"]
    authors = ""
    if task.get("author_name"):
        email = f' <{task["author_email"]}>' if task.get("author_email") else ""
        authors = _toml_list([f"{task['author_name']}{email}"])
    else:
        authors = "[]"
    mutation = report.get("mutation", {})
    difficulty = feature.get("difficulty", "medium")
    estimates = {"medium": (45, 120), "hard": (90, 240)}.get(difficulty, (60, 150))
    collect = (
        "mkdir -p /logs/artifacts && cd /app && git add -A "
        f"&& git diff --cached --binary {repo['base_commit']} -- . ':(exclude){repo['test_dir']}' "
        "> /logs/artifacts/agent.patch"
    )
    return f"""\
schema_version = "1.4"
# The agent's source changes travel to the verifier as a patch, so grading
# happens in a fresh container built from the same base commit.
artifacts = ["/logs/artifacts/agent.patch"]

[task]
name = {_toml_str(f"{task['org']}/{name}")}
version = "1.0.0"
description = {_toml_str(feature['title'])}
keywords = {_toml_list(["feature-development", repo['language'], feature['subsystem']])}

[metadata]
repository = {_toml_str(repo['name'])}
repository_url = {_toml_str(repo['url'])}
base_ref = {_toml_str(repo['base_ref'])}
base_commit = {_toml_str(repo['base_commit'])}
license = {_toml_str(repo['license'])}
task_type = "feature"
author_name = {_toml_str(task.get('author_name', ''))}
author_email = {_toml_str(task.get('author_email', ''))}
authors = {authors}
difficulty = {_toml_str(difficulty)}
category = "software_engineering"
subsystem = {_toml_str(feature['subsystem'])}
behaviour_kind = {_toml_str(feature['behaviour_kind'])}
tags = {_toml_list(["click", "python", "pytest", feature['subsystem'].replace(' ', '-')])}
expert_time_estimate_min = {float(estimates[0])}
junior_time_estimate_min = {float(estimates[1])}
fail_to_pass_count = {len(report['fail_to_pass'])}
pass_to_pass_count = {report['pass_to_pass_count']}
mutation_score = {float(mutation.get('score', 0.0))}
mutants_evaluated = {int(mutation.get('evaluated', 0))}
generator = "shipgate"

[verifier]
timeout_sec = {float(task['verifier_timeout_sec'])}
environment_mode = "separate"
network_mode = "no-network"

[[verifier.collect]]
command = {_toml_str(collect)}
timeout_sec = 120.0

[agent]
timeout_sec = {float(task['agent_timeout_sec'])}

[environment]
build_timeout_sec = {float(task['build_timeout_sec'])}
cpus = {task['cpus']}
memory_mb = {task['memory_mb']}
"""


def render_test_sh(cfg: dict) -> str:
    text = (RUNTIME / "test.sh.tmpl").read_text()
    return (text.replace("{{BASE_COMMIT}}", cfg["repo"]["base_commit"])
                .replace("{{TEST_DIR}}", cfg["repo"]["test_dir"])
                .replace("{{TEST_COMMAND}}", cfg["environment"]["test_command"])
                .replace("{{TEST_TIMEOUT}}", str(int(cfg["task"]["verifier_timeout_sec"]) - 60)))


def package(cfg: dict, cand_dir: Path) -> Path:
    paths = cfg["_paths"]
    report = read_json(cand_dir / "validation.json")
    if not report.get("ok"):
        raise SystemExit(f"refusing to package {cand_dir.name}: validation failed")
    feature = read_json(cand_dir / "feature.json")
    dest = paths.tasks / feature["slug"]
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "environment").mkdir(parents=True)
    (dest / "solution").mkdir()
    (dest / "tests" / "feature").mkdir(parents=True)

    shutil.copy(cand_dir / "instruction.md", dest / "instruction.md")
    (dest / "task.toml").write_text(render_task_toml(cfg, feature, report))
    (dest / "environment" / "Dockerfile").write_text(render_dockerfile(cfg))
    shutil.copy(cand_dir / "solution.patch", dest / "solution" / "solution.patch")
    shutil.copy(RUNTIME / "solve.sh", dest / "solution" / "solve.sh")
    (dest / "tests" / "test.sh").write_text(render_test_sh(cfg))
    shutil.copy(RUNTIME / "grade.py", dest / "tests" / "grade.py")
    shutil.copy(RUNTIME / "tf_report.py", dest / "tests" / "tf_report.py")
    shutil.copy(cand_dir / "fail_to_pass.json", dest / "tests" / "fail_to_pass.json")
    shutil.copy(cand_dir / "pass_to_pass.json", dest / "tests" / "pass_to_pass.json")
    for t in (cand_dir / "tests").glob("test_*.py"):
        shutil.copy(t, dest / "tests" / "feature" / t.name)
    for script in (dest / "solution" / "solve.sh", dest / "tests" / "test.sh"):
        script.chmod(0o755)

    mutation = report.get("mutation", {})
    (dest / "README.md").write_text(f"""\
# {feature['title']}

Generated by ShipGate from `{cfg['repo']['name']}` at
`{cfg['repo']['base_ref']}` (`{cfg['repo']['base_commit']}`).

- Subsystem: {feature['subsystem']} ({feature['behaviour_kind']})
- Reference patch: {report['lines_added']} added lines in {', '.join(report['patch_files'])}
- Code regions touched: {', '.join(report.get('regions', []))}
- fail_to_pass: {len(report['fail_to_pass'])} tests, pass_to_pass: {report['pass_to_pass_count']} tests
  ({len(report['pass_to_pass_new_guards'])} of them new regression guards)
- Mutation score of the feature tests: {mutation.get('score')} ({mutation.get('killed')}/{mutation.get('evaluated')} mutants killed)

Only `instruction.md` is shown to the agent. See the repository's
`evidence/` folder for the Harbor nop/oracle runs of this task.
""")
    log(f"  packaged {dest.relative_to(paths.root)}")
    return dest
