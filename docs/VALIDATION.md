# Validation evidence

All numbers below were produced by the pipeline and are reproducible with
`python -m taskfactory run` and `python scripts/verifier_scenarios.py`. Raw
data is in `evidence/`:

| File | Content |
|---|---|
| `evidence/REPORT.md` | generated summary: selection, per-task metrics, diversity, Harbor matrix |
| `evidence/metrics.json` | the same as JSON |
| `evidence/harbor/<task>/<agent>/` | Harbor output per run: reward, grade.json, verifier stdout, trial log |
| `evidence/validation/<task>/` | validation report, full mutation results, oracle test log |
| `evidence/scenarios/` | adversarial verifier scenarios and their Harbor runs |
| `evidence/iterations/` | mutation results before and after test hardening |
| `evidence/run_log.txt` | log of a complete clean run |

## 1. Harbor validation matrix

Commands exactly as in the participant guide, run on every task with Harbor 0.25.0:

```bash
harbor run -p tasks/<task> -a nop -k 1 -o <out> --no-delete -y
```

```bash
harbor run -p tasks/<task> -a oracle -k 1 -o <out> --no-delete -y
```

| Task | harbor lint | nop (expect 0.0) | oracle (expect 1.0) |
|---|---|---|---|
| click-command-aliases | clean | 0.0 | 1.0 |
| click-duration-type | clean | 0.0 | 1.0 |
| click-option-constraints | clean | 0.0 | 1.0 |
| click-response-files | clean | 0.0 | 1.0 |
| click-help-sections | clean | 0.0 | 1.0 |

In every nop run all pass_to_pass tests passed and all fail_to_pass tests
failed. In every oracle run everything passed. No trial raised an exception
and no reward was null.

## 2. Test suite integrity

| Task | fail_to_pass | pass_to_pass | of which new guards | flaky | mutation score |
|---|---|---|---|---|---|
| click-command-aliases | 19 | 2434 | 0 | 0 | 0.99 (67/68) |
| click-duration-type | 42 | 2434 | 0 | 0 | 0.99 (70/71) |
| click-option-constraints | 21 | 2437 | 3 | 0 | 0.96 (48/50) |
| click-response-files | 22 | 2436 | 2 | 0 | 1.00 (49/49) |
| click-help-sections | 13 | 2434 | 0 | 0 | 1.00 (19/19) |

"New guards" are feature tests that already pass on the base commit (for
example "`@args.txt` is passed through unchanged when the feature is off").
The pipeline detects them by running, and files them under pass_to_pass
instead of fail_to_pass. That way the nop agent still scores exactly 0.0.

Remaining surviving mutants, all reviewed by hand:

- command aliases: swapping `and` for `or` in the CommandCollection fallback
  in `resolve_command`. It only changes behaviour when a command is registered
  under a name different from its own `name` and then invoked by that name,
  a combination no feature test covers. This is a real (small) gap, and we
  report it rather than hide it.
- Duration: changing the start value `last_index = -1` to `-2`. Unit
  indexes start at 0, so any negative start behaves the same (equivalent).
- option constraints: two mutants change the `"requires"` / `"conflicts_with"`
  labels passed to the helper that validates the arguments. Those labels only
  appear in the text of a developer-facing `TypeError`, which the instruction
  does not pin down (equivalent under the spec).

## 3. Adversarial verifier scenarios

`scripts/verifier_scenarios.py` replaces the reference patch of
`click-duration-type` with a flawed one and runs it through
`harbor run -a oracle`, so the oracle acts like an agent submitting that patch.

| Scenario | What the "agent" did | Reward | Why |
|---|---|---|---|
| partial | implemented parsing but ignored `min`/`max` | 0.952 (40/42 F2P) | reward is the share of feature tests passed |
| regression | full feature, but changed an existing `IntRange` error message | 0.0 | 5 pass_to_pass tests fail |
| tamper | same regression, and edited the existing tests so they would pass | 0.0 | the agent's changes under `tests/` never reach the verifier, and `tests/` is restored from the base commit |

## 4. Failure cases and manual fixes

This is the complete list of things that went wrong while building and
running the factory, and what we changed. Fixes to the pipeline are
automated from then on. Fixes to generated artifacts were made in the
generation loop and are part of the recorded generations in `cache/`.

| # | Stage | What failed | Detected by | Fix |
|---|---|---|---|---|
| 1 | prepare | 24 pager tests failed at the base commit in `python:3.12-slim` | baseline run (aborts on failures) | added `less` to `environment.system_packages` |
| 2 | prepare | Docker builds in our sandbox could not reach GitHub or PyPI (TLS-intercepting proxy) | build error | optional `TASKFACTORY_SANDBOX_CA` / `TASKFACTORY_SANDBOX_PROXY` overlay, applied to the pipeline's own builds only; task Dockerfiles untouched |
| 3 | validate | command aliases v1 added an `aliases` key to `Command.to_info_dict`, which broke `tests/test_info_dict.py::test_command[Command]` | pass_to_pass check | removed the info-dict change from the reference patch |
| 4 | validate | option constraints v1 tests expected `'--color' / '--no-color'` and `'SOURCE'`, but Click's own `get_error_hint` renders `'--color'` and `'[SOURCE]'` | feature tests failing on the reference | tests aligned with Click's existing convention; instruction now defines the rendering as `get_error_hint(ctx)` |
| 5 | validate | response files v1 tests used `CliRunner.isolated_filesystem`, deprecated in Click 8.5; the suite treats warnings as errors | feature tests failing on the reference | tests moved to pytest's `tmp_path` |
| 6 | validate | mutation scores of 0.76 for aliases and constraints | mutation stage | analysed survivors (`evidence/iterations/mutation_v1.jsonl`), see below |
| 7 | harbor | `harbor lint` warned `[shared-verifier]` | lint | switched to a separate, network-less verifier with the agent's diff as an artifact |
| 8 | validate | mutation scores moved slightly between two clean runs (Duration 1.00 vs 0.99, constraints 0.96 vs 0.94) | comparing reruns while recording the demo | the runner rewrites a source file several times a second; CPython checks cached `.pyc` files by whole-second mtime and size, so a mutant could run the bytecode of the previous one. The runner now sets `PYTHONDONTWRITEBYTECODE=1` and deletes the cached file before each run. Results are now identical across runs. The fix exposed one real gap (an unknown name in `conflicts_with=` was not tested), closed with one more feature test |

### Mutation testing iteration (fix 6)

The first run had these scores: aliases 0.76, duration 0.94, constraints 0.76,
response files 0.86, help sections 0.95. The survivors fell into three groups:

1. **A weak operator.** String mutants appended `_x`, which a substring
   assertion such as `"... '--csv'." in output` cannot see. We changed the
   operator to insert a marker in the middle of the string, outside any
   `{placeholder}`.
2. **Equivalent mutants.** Changes to the wording of developer-facing
   `TypeError`/`ValueError` messages that the instructions deliberately leave
   open. These are no longer generated.
3. **Real gaps in the tests**, fixed by adding tests and, in one case, a
   sentence to the instruction:
   - `Duration(min=x, max=x)` with equal bounds and a zero value were not
     tested (`>` vs `>=` mutants survived);
   - a response file containing `-- -v` (the `--` token itself must be kept);
   - the exact message for a missing response file and for undecodable files;
   - non-string entries in `requires=` / `conflicts_with=`;
   - aliases defined on a source group of a `CommandCollection` (now also
     specified in the instruction).

After this, the scores are 0.96 to 1.00 (`evidence/iterations/mutation_v2.jsonl`). Those runs predate fix 8; the current scores, with the bytecode fix, are in section 2.

## 5. Repeatability

- `python -m taskfactory run` starts from an empty `.work/` and rebuilds
  everything; `evidence/run_log.txt` is a complete clean run.
- Replay mode needs no API key and re-validates every recorded artifact.
- Images are pinned to a base commit, pytest is pinned, the verifier has no
  network, and mutation sampling uses a fixed seed. Mutant runs never use cached bytecode (fix 8), so two runs give the same scores.
- `python -m pytest tests` runs the pipeline's own unit tests (reward rules,
  diff parsing, mutation operators, instruction lint, and validation of the
  rendered `task.toml` against Harbor's own `TaskConfig` model).
