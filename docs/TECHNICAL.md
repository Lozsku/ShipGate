# Technical explanation

## 1. Goal and approach

The brief asks for a factory, not for hand-made tasks: a program that reads a
repository at a known good commit and keeps producing realistic
feature-development tasks in Harbor's format, each proven valid by execution.

Our design principle is **the model proposes, execution decides**. A language
model is good at inventing plausible features and writing code, specs and
tests. It is not trustworthy about whether its tests really fail before and
pass after, whether it broke something, or whether its tests would notice a
wrong implementation. So every claim that matters for grading is measured in
Docker by the pipeline, never taken from the model:

| Claim | How the pipeline establishes it |
|---|---|
| The base commit is healthy | Runs the whole suite at the pinned commit; aborts on any failure |
| The feature is new | `git grep` for the new identifiers on upstream `main` |
| Tasks are really different | One subsystem and one kind of behaviour per task, then measured overlap of touched functions |
| Feature tests fail before | Runs them on the untouched base commit |
| Reference solution is correct and safe | Runs the full suite plus feature tests with the patch |
| fail_to_pass / pass_to_pass | Computed from per-test outcomes, not declared |
| Tests are not flaky | Three extra runs with identical results |
| Tests are strong | Mutation testing of the reference patch |
| The package works in Harbor | `harbor lint`, `nop` = 0.0, `oracle` = 1.0 |

## 2. Repository and commit

We chose **pallets/click** (Python, pytest).

- It has a large, fast, deterministic test suite (about 2,400 tests in about
  4 seconds), which makes per-task validation and mutation testing cheap.
- Its public API is rich in independent subsystems (dispatch, types, parsing,
  help rendering, context), which is what makes five genuinely different
  feature tasks possible.
- It builds with nothing but `pip install -e .`, which keeps the environment
  reliable for judges.

Starting commit: tag **`8.5.1`** = `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`,
the latest release when we started (November 2026). `prepare` resolves the tag
and refuses to continue if it does not point at that exact hash.

Finding during baseline: 24 pager tests fail in a plain `python:3.12-slim`
image because the `less` binary is missing. We added `less` to the
environment's system packages instead of excluding those tests, so the full
suite (2434 passed, 24 skipped by upstream markers, 1 xfail) is green and
counts as pass_to_pass.

## 3. Pipeline stages

The code lives in `taskfactory/`. Everything is driven by `factory.toml`.

1. **prepare** (`repo.py`): clones the repo, pins the commit, renders the task
   Dockerfile and builds it once, runs the suite with our pytest plugin and
   stores the baseline outcome of every test id.
2. **analyze** (`analyze.py`): AST profile of public classes, functions and
   signatures, plus test file inventory. This is the context the model gets
   for proposing features.
3. **propose** (`propose.py`): the model returns 8 ranked candidates with
   subsystem, kind of behaviour and the new public identifiers they introduce.
   Selection is mechanical: reject if any new identifier already exists on
   upstream `main`, reject if the subsystem or kind of behaviour is already
   covered, stop at 5. Every decision and its reason is logged
   (`evidence/REPORT.md`, "Feature selection"). In the recorded run, one
   candidate was rejected because Click already has "did you mean"
   suggestions upstream, one (a byte-size type) because it duplicates the
   Duration task's subsystem, one because the quota was reached.
4. **generate** (`generate.py`): for each selected feature the model writes
   three artifacts in one answer: `instruction.md`, a unified diff, and a
   pytest module. Prompts are in `taskfactory/prompts/`.
5. **validate** (`validate.py`): see section 5. If validation fails in live
   mode, the validator's report is sent back with `prompts/repair.md` and the
   model tries again (up to 3 times).
6. **package** (`package.py`): writes the Harbor folder. Refuses candidates
   that did not pass validation.
7. **harbor** (`harbor_check.py`): `harbor lint` plus the two official runs per
   task, logs copied into `evidence/harbor/`.
8. **report** (`report.py`): metrics, diversity matrix and `evidence/REPORT.md`.

## 4. Task package design

- **Environment.** `python:3.12-slim`, `git`, `less`, then
  `git fetch --depth 1 origin <base_commit>`. Fetching by hash means the
  container holds exactly one commit, so an agent cannot read later upstream
  history (where a similar feature could one day appear). Dependencies are
  pinned (`pytest==8.4.1`). Tests need no network.
- **Instruction.** Written like a real feature request, but complete: public
  API, every rule, exact user-facing error messages, edge cases, interactions
  with existing features, and a reminder that existing behaviour must not
  change. A lint step rejects instructions that leak test module names or
  grading internals.
- **Oracle.** `solve.sh` runs `git apply solution/solution.patch`.
- **Verifier.**
  - Runs in a **separate container** built from the same Dockerfile, with
    **no network** (`[verifier] environment_mode = "separate"`,
    `network_mode = "no-network"`). This is what `harbor lint` recommends.
  - A `[[verifier.collect]]` hook turns the agent's work into
    `/logs/artifacts/agent.patch` (`git diff` against the base commit,
    excluding `tests/`). The verifier applies it to a clean checkout.
  - `tests/` is restored from the base commit before grading, then the feature
    tests are added. The whole suite runs once.
  - `tf_report.py` is a 40-line pytest plugin that records one outcome per
    test id, so the image needs no extra packages (no CTRF, no network
    installs at verification time).
  - `grade.py` applies the spec's rule: any pass_to_pass failure gives 0.0,
    otherwise the reward is the share of fail_to_pass tests that pass. A test
    that is missing from the results counts as failed, so deleting or
    deselecting tests cannot help.
  - `test.sh` also works in shared mode: it only applies the patch when the
    working tree is clean.
- **Metadata.** `task.toml` records repository, URL, `base_ref`, the 40-char
  `base_commit`, licence (BSD-3-Clause), difficulty, subsystem, time
  estimates, fail_to_pass/pass_to_pass counts and the mutation score.

## 5. Validation in depth

**fail_to_pass and pass_to_pass.** Feature tests that fail on the base commit
and pass with the patch become fail_to_pass. pass_to_pass is every test that
passed at the base commit, plus any new feature test that passes both before
and after. Those act as regression guards: for example "a token like
`@args.txt` is left alone when response files are disabled". A task needs at
least 5 fail_to_pass tests.

**Mutation testing** (`taskfactory/runtime/mutation_runner.py`). For every
line the reference patch adds, the runner creates small semantic mutants with
Python's `ast` module: flip comparisons (`<` to `<=`, `in` to `not in`),
swap `and`/`or`, negate conditions, drop `not`, change constants, replace a
return value with `None`, drop a `raise` or a statement, and insert a marker
into user-facing strings. Each mutant is written to disk, the feature tests
run, and the mutant is killed if they fail. The task is rejected if fewer
than 70% are killed. Two deliberate choices:

- The text of developer-facing exceptions (`TypeError`, `ValueError` raised
  for API misuse) is not mutated, because instructions specify which
  exception is raised but not its wording. Mutating it would only produce
  mutants that the spec allows (equivalent mutants).
- String mutants insert a marker in the middle of the string, outside any
  `{placeholder}`. Our first version appended a suffix, which substring
  assertions cannot notice, so it overstated survivors. See VALIDATION.md.

**Flakiness.** Feature tests are rerun three times with the patch and must
produce identical outcomes.

**Diversity.** Measured after the fact as the Jaccard overlap of the
functions each reference patch touches (max 0.14 across all pairs, limit
0.5) and of instruction word trigrams (max 0.04).

## 6. Task variation strategy

Variation is enforced at two levels. Before generation, each candidate must
claim a subsystem and a kind of behaviour that no accepted task has. After
generation, the touched code regions are compared. The five tasks exercise
different skills:

| Task | Subsystem | Kind of work | Main skill tested |
|---|---|---|---|
| command aliases | command dispatch | name resolution, registration invariants | changing a core lookup path without breaking help, completion and errors |
| Duration type | parameter types | parsing a small grammar, bounds | new public class, precise error messages, numeric edge cases |
| option constraints | parameter validation | cross-parameter rules | reasoning about parameter sources (defaults vs env vs command line), error ordering |
| response files | argument preprocessing | file input, recursion | file I/O, relative paths, cycle detection, escaping, import-time constraints |
| help sections | help formatting | output rendering | exact text layout, ordering, hidden items |

Several tasks contain traps that only a careful engineer avoids, and that the
existing test suite catches: adding a key to `to_info_dict` breaks
`tests/test_info_dict.py`; importing `shlex` at module level breaks
`tests/test_imports.py`. The import rule is stated in the response-files
instruction; the info-dict one is covered by the general requirement that the
existing suite keeps passing. The tasks are fair, but they are not trivial.

## 7. Models and tools (declaration)

- **Claude (Anthropic), used through Claude Code.** We used it to develop the
  pipeline code and, following `taskfactory/prompts/propose.md` and
  `generate.md`, to produce the recorded generations in `cache/` (candidate
  list, instructions, reference patches and tests). These were iterated
  against this pipeline's validator until they passed. The failures and fixes
  from that loop are listed in VALIDATION.md.
- **Live mode** calls either the Anthropic Messages API (`--llm anthropic`)
  or the Google Gemini API (`--llm gemini`, `generateContent`), with the model
  id given in `TASKFACTORY_MODEL`. Both backends live in `taskfactory/llm.py`
  behind one `complete(system, prompt)` call, use the same prompts and the
  same validator, and record accepted output into `cache/`. Adding another
  provider means adding one small client class there.
- **Harbor 0.25.0** for packaging conventions, `lint`, and the nop/oracle runs.
- **Docker**, **git**, **pytest 8.4.1**, Python standard library (`ast`,
  `tomllib`, `json`, `urllib`). The pipeline has no other Python dependencies.

## 8. Reused ideas and components

- SWE-bench conventions: `fail_to_pass` / `pass_to_pass` lists.
- SWE-smith: "environment first" (build and verify the environment once, then
  generate many tasks in it) and keeping only candidates whose effect on tests
  is proven by execution.
- Mutation testing as a test-quality metric (the idea behind tools like
  mutmut). Our runner is a small standalone implementation, since it has to run
  inside the task image without extra packages.
- Harbor's task template (`harbor init`) as the starting point for the
  package layout.

## 9. Assumptions and limitations

- **Live mode was not run end to end in our sandbox**, which had no API keys
  for either provider. The submitted tasks come from replay mode. The live code
  path uses the same validator, and `tests/test_llm.py` runs both clients
  against a local fake server (request URL, headers, body, response parsing,
  error handling), but not against the real Anthropic or Gemini services.
- Replay mode validates the recorded artifacts from scratch every time, so
  "replay" never means "trust the cache".
- The pipeline is Python-first. Language-specific pieces are isolated (test
  command, outcome reporter, mutation operators); supporting zod or jsoncpp
  would mean a vitest or ctest reporter and different mutation operators.
- Mutation testing samples at most 80 mutants per task and can still include
  equivalent mutants. Scores are a strong signal, not a proof.
- Time estimates in `task.toml` are heuristics based on difficulty.
- Generated features are checked against upstream `main` at the time of the
  run. They could be implemented upstream later, which is why the environment
  only fetches the base commit.
