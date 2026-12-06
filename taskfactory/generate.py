"""Stage 4, generate (with the stage 5 validation loop).

For every selected feature this produces a candidate directory with
instruction.md, solution.patch and tests/test_feature_<name>.py.

Live mode asks the model for all three artifacts, validates them, and on
failure sends the validator's report back to the model (up to
generation.max_repair_attempts). Only a candidate that passes validation is
recorded into cache/generations/<slug>/. Replay mode copies the recorded
artifacts and validates them again from scratch, so nothing is taken on trust.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .config import PROMPTS
from .llm import LLMError, extract_tagged, make_client
from .util import log, write_json
from .validate import validate_candidate


def test_file_name(slug: str, prefix: str) -> str:
    name = slug[len(prefix) + 1:] if slug.startswith(prefix + "-") else slug
    return f"test_feature_{name.replace('-', '_')}.py"


def _render(name: str, **values: str) -> str:
    text = (PROMPTS / name).read_text()
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", v)
    return text


def _write_candidate(cand_dir: Path, instruction: str, patch: str, test_name: str, tests: str) -> None:
    if cand_dir.exists():
        shutil.rmtree(cand_dir)
    (cand_dir / "tests").mkdir(parents=True)
    (cand_dir / "instruction.md").write_text(instruction.strip() + "\n")
    (cand_dir / "solution.patch").write_text(patch if patch.endswith("\n") else patch + "\n")
    (cand_dir / "tests" / test_name).write_text(tests if tests.endswith("\n") else tests + "\n")


def _record(cfg: dict, cand_dir: Path, origin: str, attempts: list[dict]) -> None:
    dest = cfg["_paths"].cache / "generations" / cand_dir.name
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "tests").mkdir(parents=True)
    shutil.copy(cand_dir / "instruction.md", dest / "instruction.md")
    shutil.copy(cand_dir / "solution.patch", dest / "solution.patch")
    for t in (cand_dir / "tests").glob("test_*.py"):
        shutil.copy(t, dest / "tests" / t.name)
    write_json(dest / "meta.json", {"origin": origin, "attempts": attempts})


def generate_replay(cfg: dict, feature: dict, baseline: dict) -> dict:
    paths = cfg["_paths"]
    src = paths.cache / "generations" / feature["slug"]
    if not src.exists():
        raise SystemExit(f"no recorded generation for {feature['slug']} in {src}; run with a live llm ('anthropic' or 'gemini')")
    cand_dir = paths.candidate_dir(feature["slug"])
    if cand_dir.exists():
        shutil.rmtree(cand_dir)
    shutil.copytree(src, cand_dir, ignore=shutil.ignore_patterns("meta.json"))
    (cand_dir / "feature.json").write_text(json.dumps(feature, indent=2))
    log(f"replay: {feature['slug']} -> validating")
    return validate_candidate(cfg, cand_dir, baseline)


def generate_live(cfg: dict, feature: dict, baseline: dict, client) -> dict:
    paths = cfg["_paths"]
    repo = paths.repo
    prefix = cfg["repo"]["name"].split("/")[-1]
    test_name = test_file_name(feature["slug"], prefix)
    sources = []
    for rel in feature.get("touched_modules", []):
        p = repo / rel
        if p.exists():
            sources.append(f'<file path="{rel}">\n{p.read_text()}\n</file>')
    system = _render("system.md", REPO=cfg["repo"]["name"])
    prompt = _render(
        "generate.md",
        REPO=cfg["repo"]["name"], BASE_REF=cfg["repo"]["base_ref"], BASE_COMMIT=cfg["repo"]["base_commit"],
        FEATURE=json.dumps(feature, indent=2), SOURCES="\n\n".join(sources),
        SOURCE_DIR=cfg["repo"]["source_dir"], TEST_FILE=test_name,
    )
    cand_dir = paths.candidate_dir(feature["slug"])
    attempts: list[dict] = []
    report: dict = {"ok": False, "errors": ["not attempted"]}
    for attempt in range(cfg["generation"]["max_repair_attempts"] + 1):
        log(f"live: {feature['slug']} attempt {attempt + 1}")
        text = client.complete(system, prompt, max_tokens=32000)
        parts = {t: extract_tagged(text, t) for t in ("instruction", "patch", "tests")}
        missing = [k for k, v in parts.items() if not v]
        if missing:
            attempts.append({"attempt": attempt + 1, "ok": False, "errors": [f"missing blocks: {missing}"]})
            prompt += f"\n\nYour answer was missing these blocks: {missing}. Answer with all three."
            continue
        _write_candidate(cand_dir, parts["instruction"], parts["patch"], test_name, parts["tests"])
        (cand_dir / "feature.json").write_text(json.dumps(feature, indent=2))
        report = validate_candidate(cfg, cand_dir, baseline)
        attempts.append({"attempt": attempt + 1, "ok": report["ok"], "errors": report["errors"]})
        if report["ok"]:
            _record(cfg, cand_dir, f"live:{client.model}", attempts)
            break
        prompt = _render(
            "repair.md", REPORT="\n".join(report["errors"]), INSTRUCTION=parts["instruction"],
            PATCH=parts["patch"], TESTS=parts["tests"],
        )
    write_json(cand_dir / "attempts.json", attempts)
    return report


def generate_all(cfg: dict, features: list[dict], baseline: dict) -> list[dict]:
    reports = []
    client = None
    if cfg["generation"]["llm"] != "replay":
        try:
            client = make_client(cfg["generation"]["llm"])
        except LLMError as e:
            raise SystemExit(str(e)) from e
    for feature in features:
        if client is None:
            reports.append(generate_replay(cfg, feature, baseline))
        else:
            reports.append(generate_live(cfg, feature, baseline, client))
    return reports
