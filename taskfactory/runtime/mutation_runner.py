"""Mutation testing of a reference solution, run inside the task container.

Input (JSON file given as argv[1]):
  {"targets": {"src/click/core.py": [12, 13, ...]},   # lines added by the patch
   "test_files": ["tests/test_feature_x.py"],
   "test_command": "python -m pytest -p no:cacheprovider -q",
   "max_mutants": 80,
   "out": "/out/mutation.json"}

For every AST node that starts on an added line, small semantic changes are
generated (flip a comparison, swap and/or, negate a condition, change a
constant, drop a raise, return None, ...). Each mutant is written to disk, the
feature tests are run, and the mutant counts as killed when they fail. The
original file is restored after every mutant.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import copy
import json
import random
import shlex
import subprocess
import sys
import time

CMP_SWAP = {
    ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In,
    ast.Is: ast.IsNot, ast.IsNot: ast.Is,
}
BIN_SWAP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.Div: ast.Mult}


def _docstring_ids(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                ids.add(id(body[0].value))
    return ids


# Exceptions raised for API misuse by the developer (not for end-user input).
# Instructions specify which of these are raised but not their exact wording,
# so changing their text yields mutants that are equivalent under the spec.
DEV_EXCEPTIONS = {"TypeError", "ValueError", "RuntimeError", "AssertionError"}


def _developer_message_ids(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
            func = node.exc.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if name in DEV_EXCEPTIONS:
                ids |= {id(n) for n in ast.walk(node.exc) if isinstance(n, ast.Constant)}
    return ids


def _mangle(text: str) -> str:
    """Insert a marker near the middle of a string, outside any {placeholder},
    so that both exact and substring assertions can notice the change."""
    depth = 0
    best = None
    mid = len(text) // 2
    for i, ch in enumerate(text):
        if depth == 0 and (best is None or abs(i - mid) < abs(best - mid)):
            best = i
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
    best = mid if best is None else best
    return text[:best] + "<~>" + text[best:]


def candidate_mutations(tree: ast.AST, lines: set[int]):
    """Yield (description, path_to_node, mutate_fn) for nodes on added lines."""
    docstrings = _docstring_ids(tree)
    dev_messages = _developer_message_ids(tree)
    out = []

    def visit(node, path):
        lineno = getattr(node, "lineno", None)
        on_line = lineno in lines
        if on_line:
            if isinstance(node, ast.Compare):
                for i, op in enumerate(node.ops):
                    if type(op) in CMP_SWAP:
                        out.append((f"L{lineno}: compare {type(op).__name__}->{CMP_SWAP[type(op)].__name__}", path,
                                    ("cmp", i)))
            elif isinstance(node, ast.BoolOp):
                out.append((f"L{lineno}: boolop {type(node.op).__name__} swapped", path, ("boolop",)))
            elif isinstance(node, ast.BinOp) and type(node.op) in BIN_SWAP:
                out.append((f"L{lineno}: binop {type(node.op).__name__}->{BIN_SWAP[type(node.op)].__name__}", path,
                            ("binop",)))
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                out.append((f"L{lineno}: drop 'not'", path, ("dropnot",)))
            elif isinstance(node, (ast.If, ast.While)):
                out.append((f"L{lineno}: negate condition", path, ("negate",)))
            elif isinstance(node, ast.Constant) and id(node) not in docstrings:
                v = node.value
                if isinstance(v, bool):
                    out.append((f"L{lineno}: {v}->{not v}", path, ("const", not v)))
                elif isinstance(v, int):
                    out.append((f"L{lineno}: {v}->{v + 1}", path, ("const", v + 1)))
                elif isinstance(v, str) and v and id(node) not in dev_messages:
                    out.append((f"L{lineno}: string constant changed", path, ("const", _mangle(v))))
            elif isinstance(node, ast.Return) and node.value is not None and not (
                isinstance(node.value, ast.Constant) and node.value.value is None
            ):
                out.append((f"L{lineno}: return None", path, ("retnone",)))
            elif isinstance(node, ast.Raise):
                out.append((f"L{lineno}: drop raise", path, ("dropraise",)))
            elif isinstance(node, (ast.AugAssign, ast.Expr)) and not (
                isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
            ):
                out.append((f"L{lineno}: drop statement", path, ("dropstmt",)))
        for field, value in ast.iter_fields(node):
            if isinstance(value, list):
                for i, item in enumerate(value):
                    if isinstance(item, ast.AST):
                        visit(item, path + [(field, i)])
            elif isinstance(value, ast.AST):
                visit(value, path + [(field, None)])

    visit(tree, [])
    return out


def _get(tree, path):
    node = tree
    for field, idx in path:
        node = getattr(node, field)
        if idx is not None:
            node = node[idx]
    return node


def _replace(tree, path, new):
    parent = _get(tree, path[:-1])
    field, idx = path[-1]
    if idx is None:
        setattr(parent, field, new)
    else:
        getattr(parent, field)[idx] = new


def apply_mutation(tree, path, op):
    tree = copy.deepcopy(tree)
    node = _get(tree, path)
    kind = op[0]
    if kind == "cmp":
        node.ops[op[1]] = CMP_SWAP[type(node.ops[op[1]])]()
    elif kind == "boolop":
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif kind == "binop":
        node.op = BIN_SWAP[type(node.op)]()
    elif kind == "dropnot":
        _replace(tree, path, node.operand)
    elif kind == "negate":
        node.test = ast.UnaryOp(op=ast.Not(), operand=node.test)
    elif kind == "const":
        node.value = op[1]
    elif kind == "retnone":
        node.value = ast.Constant(value=None)
    elif kind in ("dropraise", "dropstmt"):
        _replace(tree, path, ast.Pass())
    return ast.fix_missing_locations(tree)


def main() -> int:
    with open(sys.argv[1], encoding="utf-8") as f:
        cfg = json.load(f)

    cmd = shlex.split(cfg["test_command"]) + ["-x", *cfg["test_files"]]
    timeout = cfg.get("timeout", 120)
    # Mutants are written several times a second. CPython validates .pyc files by
    # source mtime (whole seconds) and size, so a cached .pyc could be reused for a
    # different mutant. Never write bytecode, and drop any that exists.
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for target in cfg["targets"]:
        _drop_pyc(target)

    base = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    if base.returncode != 0:
        print(base.stdout[-3000:])
        raise SystemExit("feature tests do not pass on the unmutated solution")

    all_mutants = []
    for path, lines in sorted(cfg["targets"].items()):
        with open(path, encoding="utf-8") as f:
            src = f.read()
        tree = ast.parse(src)
        for desc, node_path, op in candidate_mutations(tree, set(lines)):
            all_mutants.append((path, src, tree, desc, node_path, op))

    total_candidates = len(all_mutants)
    selected = _select(cfg, total_candidates, random.Random(1234))
    results = []

    for index in selected:
        path, src, tree, desc, node_path, op = all_mutants[index]
        try:
            mutated = ast.unparse(apply_mutation(tree, node_path, op))
        except Exception as e:  # noqa: BLE001
            results.append({"file": path, "mutation": desc, "status": "invalid", "detail": str(e)})
            continue
        with open(path, "w", encoding="utf-8") as f:
            f.write(mutated)
        _drop_pyc(path)
        start = time.time()
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
            status = "survived" if proc.returncode == 0 else "killed"
        except subprocess.TimeoutExpired:
            status = "killed"  # a hang is caught by the verifier timeout
        finally:
            with open(path, "w", encoding="utf-8") as f:
                f.write(src)
            _drop_pyc(path)
        results.append({"file": path, "mutation": desc, "status": status,
                        "seconds": round(time.time() - start, 2)})
        print(f"[{status:8}] {path} {desc}", flush=True)

    valid = [r for r in results if r["status"] in ("killed", "survived")]
    killed = sum(r["status"] == "killed" for r in valid)
    report = {
        "candidates": total_candidates,
        "evaluated": len(valid),
        "killed": killed,
        "survived": len(valid) - killed,
        "score": round(killed / len(valid), 4) if valid else 0.0,
        "mutants": results,
    }
    with open(cfg["out"], "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"mutation score {report['score']} ({killed}/{len(valid)})")
    return 0


def _drop_pyc(path: str) -> None:
    try:
        os.remove(importlib.util.cache_from_source(os.path.abspath(path)))
    except OSError:
        pass


def _select(cfg, total: int, rng: random.Random) -> list[int]:
    limit = cfg["max_mutants"]
    if total <= limit:
        return list(range(total))
    return sorted(rng.sample(range(total), limit))


if __name__ == "__main__":
    sys.exit(main())
