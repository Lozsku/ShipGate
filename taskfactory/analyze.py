"""Stage 2, analyze: build a compact map of the repository's public surface.

The profile feeds the proposal prompt (so the model knows what exists) and the
later checks (novelty, diversity, touched regions)."""

from __future__ import annotations

import ast
from pathlib import Path

from .util import log, write_json


def _signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = [a.arg for a in node.args.posonlyargs + node.args.args]
    if node.args.vararg:
        args.append("*" + node.args.vararg.arg)
    args += [a.arg for a in node.args.kwonlyargs]
    if node.args.kwarg:
        args.append("**" + node.args.kwarg.arg)
    return f"{node.name}({', '.join(args)})"


def _doc(node: ast.AST) -> str:
    doc = ast.get_docstring(node) or ""
    return doc.strip().splitlines()[0][:120] if doc.strip() else ""


def profile_module(path: Path, rel: str) -> dict:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    items = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            methods = [
                _signature(n) for n in node.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                and (not n.name.startswith("_") or n.name == "__init__")
            ]
            items.append({"kind": "class", "name": node.name, "doc": _doc(node), "methods": methods})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            items.append({"kind": "function", "name": node.name, "signature": _signature(node), "doc": _doc(node)})
    return {
        "module": rel,
        "lines": len(path.read_text(encoding="utf-8").splitlines()),
        "doc": _doc(tree),
        "public": items,
    }


def regions_for_lines(path: Path, lines: set[int]) -> set[str]:
    """Map line numbers to the qualified names of the functions containing them."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{prefix}{child.name}"
                end = getattr(child, "end_lineno", child.lineno)
                if any(child.lineno <= ln <= end for ln in lines):
                    if isinstance(child, ast.ClassDef):
                        before = len(found)
                        visit(child, name + ".")
                        if len(found) == before:
                            found.add(name)
                    else:
                        found.add(name)
            else:
                visit(child, prefix)

    visit(tree, "")
    covered = {ln for ln in lines}
    if not found and covered:
        found.add("<module>")
    return found


def analyze(cfg: dict) -> dict:
    paths = cfg["_paths"]
    repo = paths.repo
    src = repo / cfg["repo"]["source_dir"]
    modules = [profile_module(p, str(p.relative_to(repo))) for p in sorted(src.glob("*.py"))]
    tests_dir = repo / cfg["repo"]["test_dir"]
    test_files = {}
    for p in sorted(tests_dir.rglob("test_*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        n = sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test")
                for n in ast.walk(tree))
        test_files[str(p.relative_to(repo))] = n
    profile = {
        "repo": cfg["repo"]["name"],
        "base_commit": cfg["repo"]["base_commit"],
        "modules": modules,
        "test_files": test_files,
    }
    write_json(paths.work / "repo_profile.json", profile)
    log(f"profiled {len(modules)} modules, {len(test_files)} test files")
    return profile


def profile_as_text(profile: dict, max_chars: int = 18000) -> str:
    out = []
    for m in profile["modules"]:
        out.append(f"## {m['module']} ({m['lines']} lines) {m['doc']}")
        for item in m["public"]:
            if item["kind"] == "class":
                out.append(f"- class {item['name']}: {item['doc']}")
                if item["methods"]:
                    out.append("    methods: " + ", ".join(item["methods"][:25]))
            else:
                out.append(f"- def {item['signature']}: {item['doc']}")
    text = "\n".join(out)
    return text[:max_chars]
