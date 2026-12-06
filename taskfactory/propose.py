"""Stage 3, propose: get candidate features and select a diverse, novel set.

Selection rules, applied in order of the model's ranking (hard before medium):
  1. novelty: none of the candidate's new public identifiers may already exist
     on the upstream development branch (checked with git grep, not trust);
  2. diversity: each accepted task must cover a subsystem and a kind of
     behaviour that no previously accepted task covers;
  3. quota: stop at generation.num_tasks.
Every decision is written to .work/selection.json with its reason.
"""

from __future__ import annotations

import re

from .analyze import profile_as_text
from .config import PROMPTS
from .llm import LLMError, extract_json, make_client
from .util import log, read_json, run, write_json


def _render(name: str, **values: str) -> str:
    text = (PROMPTS / name).read_text()
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", v)
    return text


def slug_prefix(cfg: dict) -> str:
    return cfg["repo"]["name"].split("/")[-1]


def get_candidates(cfg: dict, profile: dict) -> list[dict]:
    paths = cfg["_paths"]
    store = paths.cache / "proposals" / "candidates.json"
    if cfg["generation"]["llm"] == "replay":
        log(f"replay: loading candidates from {store.relative_to(paths.root)}")
        return read_json(store)["candidates"]

    try:
        client = make_client(cfg["generation"]["llm"])
    except LLMError as e:
        raise SystemExit(str(e)) from e
    system = _render("system.md", REPO=cfg["repo"]["name"])
    prompt = _render(
        "propose.md",
        REPO=cfg["repo"]["name"], BASE_REF=cfg["repo"]["base_ref"], BASE_COMMIT=cfg["repo"]["base_commit"],
        PROFILE=profile_as_text(profile), N=str(cfg["generation"]["num_candidates"]),
        SLUG_PREFIX=slug_prefix(cfg),
    )
    log("asking the model for candidate features")
    candidates = extract_json(client.complete(system, prompt))
    write_json(store, {"origin": f"live:{client.model}", "prompt": prompt, "candidates": candidates})
    return candidates


def upstream_hits(cfg: dict, symbol: str) -> list[str]:
    """Return upstream files that already contain the identifier."""
    repo = cfg["_paths"].repo
    ref = f"origin/{cfg['repo']['upstream_ref']}"
    word = symbol.split(".")[-1]
    proc = run(["git", "grep", "-l", "-w", "-e", word, ref, "--", cfg["repo"]["source_dir"]],
               cwd=repo, check=False)
    return [line.split(":", 1)[-1] for line in proc.stdout.splitlines() if line.strip()]


def select(cfg: dict, profile: dict) -> list[dict]:
    paths = cfg["_paths"]
    run(["git", "fetch", "-q", "origin", cfg["repo"]["upstream_ref"]], cwd=paths.repo, timeout=900)
    upstream_sha = run(["git", "rev-parse", f"origin/{cfg['repo']['upstream_ref']}"], cwd=paths.repo).stdout.strip()

    candidates = get_candidates(cfg, profile)
    rank = {"hard": 0, "medium": 1}
    ordered = sorted(enumerate(candidates), key=lambda p: (rank.get(p[1].get("difficulty"), 2), p[0]))

    accepted: list[dict] = []
    decisions = []
    subsystems: set[str] = set()
    kinds: set[str] = set()
    for _, cand in ordered:
        slug = cand["slug"]
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
            decisions.append({"slug": slug, "accepted": False, "reason": "invalid slug"})
            continue
        hits = {s: upstream_hits(cfg, s) for s in cand.get("new_symbols", [])}
        hits = {s: h for s, h in hits.items() if h}
        if hits:
            decisions.append({"slug": slug, "accepted": False,
                              "reason": f"already exists upstream ({upstream_sha[:12]}): {hits}"})
            continue
        if not cand.get("new_symbols"):
            decisions.append({"slug": slug, "accepted": False, "reason": "no new public identifiers named"})
            continue
        sub = cand["subsystem"].lower()
        kind = cand["behaviour_kind"].lower()
        if sub in subsystems or kind in kinds:
            decisions.append({"slug": slug, "accepted": False,
                              "reason": f"overlaps an accepted task (subsystem={sub!r}, kind={kind!r})"})
            continue
        if len(accepted) >= cfg["generation"]["num_tasks"]:
            decisions.append({"slug": slug, "accepted": False, "reason": "quota reached"})
            continue
        accepted.append(cand)
        subsystems.add(sub)
        kinds.add(kind)
        decisions.append({"slug": slug, "accepted": True,
                          "reason": f"novel vs upstream {upstream_sha[:12]}; new subsystem {sub!r}, kind {kind!r}"})

    write_json(paths.work / "selection.json", {
        "upstream_ref": cfg["repo"]["upstream_ref"], "upstream_commit": upstream_sha,
        "decisions": decisions, "accepted": [c["slug"] for c in accepted],
    })
    for d in decisions:
        log(f"  {'ACCEPT' if d['accepted'] else 'reject'} {d['slug']}: {d['reason']}")
    if len(accepted) < cfg["generation"]["num_tasks"]:
        raise SystemExit(f"only {len(accepted)} candidates survived selection")
    return accepted
