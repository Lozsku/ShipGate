"""Unit tests for the factory itself (no Docker needed). Run: python -m pytest tests"""

import ast
import importlib.util
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from taskfactory.config import RUNTIME, load_config  # noqa: E402
from taskfactory.package import render_task_toml, render_test_sh  # noqa: E402
from taskfactory.validate import added_lines, lint_instruction  # noqa: E402


def _load(name):
    spec = importlib.util.spec_from_file_location(name, RUNTIME / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


grade = _load("grade").grade
mr = _load("mutation_runner")


def test_grade_full_and_zero():
    f2p, p2p = ["t::a", "t::b"], ["o::x"]
    assert grade({"t::a": "passed", "t::b": "passed", "o::x": "passed"}, f2p, p2p)["reward"] == 1.0
    assert grade({"t::a": "failed", "t::b": "failed", "o::x": "passed"}, f2p, p2p)["reward"] == 0.0


def test_grade_partial_credit():
    r = grade({"t::a": "passed", "t::b": "failed", "o::x": "passed"}, ["t::a", "t::b"], ["o::x"])
    assert r["reward"] == 0.5


def test_grade_regression_zeroes_reward():
    r = grade({"t::a": "passed", "o::x": "failed"}, ["t::a"], ["o::x"])
    assert r["reward"] == 0.0 and r["p2p_failed"] == 1


def test_grade_missing_tests_count_as_failures():
    # deleting or deselecting a regression test must not help
    assert grade({"t::a": "passed"}, ["t::a"], ["o::x"])["reward"] == 0.0
    assert grade({"o::x": "passed"}, ["t::a"], ["o::x"])["reward"] == 0.0


def test_grade_skips_are_not_passes():
    assert grade({"t::a": "skipped", "o::x": "passed"}, ["t::a"], ["o::x"])["reward"] == 0.0


def test_added_lines_parser():
    patch = """\
diff --git a/f.py b/f.py
--- a/f.py
+++ b/f.py
@@ -1,3 +1,4 @@
 a
-b
+B
+C
 d
@@ -10,2 +11,3 @@
 x
+y
 z
"""
    assert added_lines(patch) == {"f.py": [2, 3, 12]}


def test_mutation_operators_cover_added_lines_only():
    src = "def f(x):\n    if x > 1:\n        return x + 1\n    raise ValueError('bad input')\n"
    tree = ast.parse(src)
    muts = mr.candidate_mutations(tree, {2, 3})
    descs = [m[0] for m in muts]
    assert any("compare Gt->GtE" in d for d in descs)
    assert any("return None" in d for d in descs)
    assert not any(d.startswith("L4") for d in descs)
    for _, path, op in muts:
        assert ast.unparse(mr.apply_mutation(tree, path, op)) != ast.unparse(tree)


def test_developer_exception_text_is_not_mutated():
    src = "def f(x):\n    raise ValueError('bad input')\n"
    muts = mr.candidate_mutations(ast.parse(src), {2})
    assert [m[0] for m in muts] == ["L2: drop raise"]


def test_mangle_keeps_placeholders_intact():
    out = mr._mangle("{value!r} is below the minimum of {min}.")
    assert "{value!r}" in out and "{min}" in out and "<~>" in out


def test_instruction_lint():
    good = "The repository in /app ... " + "x" * 900
    assert lint_instruction(good, ["test_feature_x.py"]) == []
    bad = "see test_feature_x and fail_to_pass"
    problems = lint_instruction(bad, ["test_feature_x.py"])
    assert len(problems) == 4


def test_rendered_task_toml_is_valid():
    cfg = load_config()
    feature = {"slug": "click-demo", "title": "Demo", "subsystem": "s", "behaviour_kind": "k", "difficulty": "hard"}
    report = {"fail_to_pass": ["a"], "pass_to_pass_count": 3, "mutation": {"score": 0.9, "evaluated": 10}}
    text = render_task_toml(cfg, feature, report)
    data = tomllib.loads(text)
    assert data["metadata"]["base_commit"] == cfg["repo"]["base_commit"]
    assert len(data["metadata"]["base_commit"]) == 40
    assert data["verifier"]["environment_mode"] == "separate"
    harbor_config = pytest.importorskip("harbor.models.task.config")
    harbor_config.TaskConfig.model_validate(data)


def test_rendered_test_sh_has_no_placeholders():
    text = render_test_sh(load_config())
    assert "{{" not in text and load_config()["repo"]["base_commit"] in text


def test_committed_tasks_match_spec_layout():
    tasks = sorted(p for p in (ROOT / "tasks").iterdir() if p.is_dir())
    assert len(tasks) >= 5
    for t in tasks:
        for rel in ("instruction.md", "task.toml", "environment/Dockerfile", "solution/solve.sh",
                    "solution/solution.patch", "tests/test.sh", "tests/fail_to_pass.json", "tests/pass_to_pass.json"):
            assert (t / rel).exists(), f"{t.name} lacks {rel}"
