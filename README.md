# ShipGate

**A coding task factory: the model proposes, execution decides what ships.**

An automated pipeline that reads a real open source repository and produces
Harbor 0.25 task packages for **feature development**: new behaviour that a
maintainer could plausibly merge, each with a precise spec, a reference
implementation and a test suite that has been proven by execution.

Track 1 (Coding Task Factory) submission for the Innodata AI Hackathon by
team **ShipGate** (team leader: Harsha Vardhan Somisetty).

- Repository: [`pallets/click`](https://github.com/pallets/click)
- Starting commit: release `8.5.1`, `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
  (2434 existing tests pass, 24 skipped, 1 xfail, 0 failures)
- Output: 5 validated tasks in [`tasks/`](tasks/)

## Results at a glance

| Task | What the agent must build | F2P | P2P | Mutation score | nop | oracle |
|---|---|---|---|---|---|---|
| [`click-command-aliases`](tasks/click-command-aliases) | Subcommand aliases: resolution, conflicts, help, suggestions | 19 | 2434 | 0.99 | 0.0 | 1.0 |
| [`click-duration-type`](tasks/click-duration-type) | `click.Duration` type parsing `1h30m` into `timedelta` with bounds | 42 | 2434 | 0.99 | 0.0 | 1.0 |
| [`click-option-constraints`](tasks/click-option-constraints) | `requires=` / `conflicts_with=` between options | 21 | 2437 | 0.96 | 0.0 | 1.0 |
| [`click-response-files`](tasks/click-response-files) | `@file` argument expansion with nesting, escaping and cycle detection | 22 | 2436 | 1.00 | 0.0 | 1.0 |
| [`click-help-sections`](tasks/click-help-sections) | Named option sections in `--help` output | 13 | 2434 | 1.00 | 0.0 | 1.0 |

Every task passes `harbor lint` with no findings, scores 0.0 with the `nop`
agent and 1.0 with the `oracle` agent. The verifier was also attacked with a
partial solution (0.95), a regression (0.0) and a test-tampering agent (0.0).
Full numbers are in [`evidence/REPORT.md`](evidence/REPORT.md) and
[`docs/VALIDATION.md`](docs/VALIDATION.md).

## Quick start

Requirements: Linux or macOS with Docker running, Python 3.11 or newer, git.

```bash
git clone https://github.com/Lozsku/ShipGate.git
```

```bash
cd ShipGate
```

```bash
python3 -m venv .venv
```

```bash
. .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

```bash
python -m taskfactory run
```

`run` executes every stage below from scratch and takes about 12 minutes on a
laptop (most of it is Harbor building containers). No API key is needed: by
default the model outputs recorded in [`cache/`](cache/) are replayed, and
every one of them is validated again from zero. See "Live generation" to call
the model instead.

To check a single task by hand with the exact commands from the spec:

```bash
harbor run -p tasks/click-duration-type -a nop -k 1 -o out/nop --no-delete -y
```

```bash
harbor run -p tasks/click-duration-type -a oracle -k 1 -o out/oracle --no-delete -y
```

## What the pipeline does

```
factory.toml
    |
 1 prepare   clone repo, verify tag == pinned 40-char commit, build image,
    |        run the full suite, refuse to continue if anything fails
 2 analyze   AST map of the public API and test files
 3 propose   model proposes 8 candidate features
    |        -> novelty: new identifiers must not exist on upstream main (git grep)
    |        -> diversity: one task per subsystem and per kind of behaviour
 4 generate  model writes instruction.md + reference patch + feature tests
 5 validate  in Docker, no network:
    |          patch applies and only touches src/
    |          feature tests fail on the base commit
    |          full suite + feature tests pass with the patch (no regressions)
    |          fail_to_pass / pass_to_pass computed from real outcomes
    |          3 reruns to catch flaky tests
    |          mutation testing of the reference patch (>= 0.70 killed)
    |          instruction lint (no leaked test names, self-contained)
    |        on failure the report goes back to the model (repair loop)
 6 package   write the Harbor task folder
 7 harbor    harbor lint, nop (expect 0.0), oracle (expect 1.0)
 8 report    evidence/REPORT.md, evidence/metrics.json
```

Each stage can be run on its own: `python -m taskfactory prepare | generate | package | harbor | report`.

## Task package layout

```
tasks/<name>/
  instruction.md                 the only file the agent sees
  task.toml                      base_commit, licence, limits, metrics
  environment/Dockerfile         click at the base commit (only that commit is fetched)
  solution/solve.sh              oracle: git apply solution.patch
  solution/solution.patch        reference implementation
  tests/test.sh                  verifier entry point
  tests/grade.py                 reward rules from the spec
  tests/tf_report.py             pytest plugin: one outcome per test id
  tests/fail_to_pass.json        SWE-bench style lists
  tests/pass_to_pass.json
  tests/feature/test_feature_*.py
```

The verifier runs in a **separate container** (`environment_mode = "separate"`,
no network). The agent's source changes reach it as a patch artifact, existing
tests are restored from the base commit, and any test that is missing from the
results counts as failed. So an agent cannot raise its reward by editing,
deleting or deselecting tests.

## Live generation

The factory can call either Claude (Anthropic) or Gemini (Google). Both go
through the same prompts and the same validator: the model only proposes, and
execution in Docker decides what ships, whichever model wrote it.

With Claude:

```bash
export ANTHROPIC_API_KEY=...
```

```bash
export TASKFACTORY_MODEL=<Claude model id>
```

```bash
python -m taskfactory run --llm anthropic
```

With Gemini (`GOOGLE_API_KEY` also works):

```bash
export GEMINI_API_KEY=...
```

```bash
export TASKFACTORY_MODEL=<Gemini model id>
```

```bash
python -m taskfactory run --llm gemini
```

You can also set `llm = "anthropic"` or `llm = "gemini"` in `factory.toml`
instead of passing `--llm`. `ANTHROPIC_BASE_URL` and `GEMINI_BASE_URL` point
the clients at a proxy or gateway if you need one.

Accepted generations are written back to `cache/`, so a live run can be
replayed later. Change `[repo]` in `factory.toml` to point the factory at
another commit.

## Running behind a TLS-intercepting proxy

If containers cannot reach GitHub or PyPI directly, set
`TASKFACTORY_SANDBOX_CA` (a CA bundle) and optionally
`TASKFACTORY_SANDBOX_PROXY` (a proxy URL reachable from containers). The
pipeline then adds those settings to its own image builds only. The
Dockerfiles in `tasks/` never contain them. We needed this in our development
sandbox; normal machines do not.

## Repository layout

```
taskfactory/          the pipeline (Python, standard library only)
  runtime/            files shipped into containers and tasks
  prompts/            prompt templates
cache/                recorded model outputs (replay mode)
tasks/                generated Harbor tasks (the sample output)
evidence/             reports, Harbor logs, mutation results, scenarios
scripts/              adversarial verifier scenarios
tests/                unit tests for the pipeline itself
docs/                 technical explanation, validation, demo script
```

## Documentation

- [docs/TECHNICAL.md](docs/TECHNICAL.md): design decisions, assumptions, reused components, models and tools, variation strategy
- [docs/VALIDATION.md](docs/VALIDATION.md): validation matrix, mutation testing, adversarial scenarios, failure cases and manual fixes
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md): walkthrough video script (the video and the slide deck are submitted through the hackathon form)
- [docs/CRITERIA_CHECK.md](docs/CRITERIA_CHECK.md): every requirement of the participant guide and where it is met
