"""Command line entry point.

    python -m taskfactory run            # everything, end to end
    python -m taskfactory prepare        # clone, pin commit, build image, baseline
    python -m taskfactory generate       # analyze + propose + generate + validate
    python -m taskfactory package        # write Harbor task folders
    python -m taskfactory harbor         # harbor nop + oracle on every task
    python -m taskfactory report         # evidence/REPORT.md and metrics.json
"""

from __future__ import annotations

import argparse
import time

from . import analyze, generate, harbor_check, package, propose, repo, report
from .config import load_config
from .util import log, read_json


def _features(cfg: dict) -> list[dict]:
    paths = cfg["_paths"]
    profile = analyze.analyze(cfg)
    return propose.select(cfg, profile)


def stage_generate(cfg: dict) -> list[dict]:
    paths = cfg["_paths"]
    baseline = read_json(paths.work / "baseline.json")
    features = _features(cfg)
    reports = generate.generate_all(cfg, features, baseline)
    failed = [r["slug"] for r in reports if not r.get("ok")]
    if failed:
        raise SystemExit(f"validation failed for: {failed}")
    return reports


def stage_package(cfg: dict) -> list:
    paths = cfg["_paths"]
    selection = read_json(paths.work / "selection.json")
    return [package.package(cfg, paths.candidate_dir(slug)) for slug in selection["accepted"]]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="taskfactory", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=["run", "prepare", "generate", "package", "harbor", "report"])
    ap.add_argument("--config", default=None, help="path to factory.toml")
    ap.add_argument("--llm", choices=["replay", "anthropic", "gemini"], help="override generation.llm")
    ap.add_argument("--rebuild", action="store_true", help="rebuild the base image")
    ap.add_argument("--skip-harbor", action="store_true", help="run: skip the harbor stage")
    args = ap.parse_args(argv)

    cfg = load_config(None if args.config is None else __import__("pathlib").Path(args.config))
    if args.llm:
        cfg["generation"]["llm"] = args.llm
    timings: dict[str, float] = {}

    def timed(name, fn, *a, **kw):
        log(f"== {name}")
        t0 = time.time()
        out = fn(*a, **kw)
        timings[name] = round(time.time() - t0, 1)
        return out

    if args.stage in ("run", "prepare"):
        timed("prepare", repo.prepare, cfg, rebuild=args.rebuild)
    if args.stage in ("run", "generate"):
        timed("generate+validate", stage_generate, cfg)
    if args.stage in ("run", "package"):
        timed("package", stage_package, cfg)
    if args.stage in ("run", "harbor") and not args.skip_harbor:
        timed("harbor", harbor_check.check_all, cfg)
    if args.stage in ("run", "report"):
        timed("report", report.write_report, cfg, timings)
    log(f"done: {timings}")
    return 0
