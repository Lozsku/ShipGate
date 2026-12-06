from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = Path(__file__).resolve().parent / "runtime"
PROMPTS = Path(__file__).resolve().parent / "prompts"


@dataclass
class Paths:
    root: Path

    @property
    def work(self) -> Path:
        return self.root / ".work"

    @property
    def repo(self) -> Path:
        return self.work / "repo"

    @property
    def cache(self) -> Path:
        return self.root / "cache"

    @property
    def tasks(self) -> Path:
        return self.root / "tasks"

    @property
    def evidence(self) -> Path:
        return self.root / "evidence"

    def candidate_dir(self, slug: str) -> Path:
        return self.work / "candidates" / slug


def load_config(path: Path | None = None) -> dict:
    path = path or ROOT / "factory.toml"
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    cfg["_paths"] = Paths(ROOT)
    return cfg


def image_tag(cfg: dict) -> str:
    repo = cfg["repo"]["name"].replace("/", "-").lower()
    return f"taskfactory/{repo}:{cfg['repo']['base_commit'][:12]}"
