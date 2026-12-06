# Walkthrough video script (about 5 minutes)

Record a terminal at a large font size with a browser or editor next to it.
Start the long run before recording, or speed up the build parts in editing.

## 0:00 Intro (20 s)

Say: "This is our Track 1 task factory. It reads pallets/click at release
8.5.1 and produces Harbor feature-development tasks. The model proposes;
execution in Docker decides what ships."

Show: `README.md`, the results table.

## 0:20 Configuration (20 s)

```bash
cat factory.toml
```

Point at the pinned 40-character `base_commit`, the replay/live switch, the
mutation threshold, and the number of tasks.

## 0:40 Run the pipeline end to end (2 min)

```bash
python -m taskfactory run 2>&1 | tee demo_run.log
```

Narrate while it runs:

1. **prepare**: "It clones click, checks that the tag still points at the
   pinned hash, builds the image and runs all 2,434 existing tests. If one
   fails, it stops."
2. **propose**: "Eight candidates. Here it rejects 'did you mean' suggestions
   because they already exist on upstream main (it greps for them), and a
   byte-size type because the Duration task already covers that subsystem."
3. **generate + validate**: "For each task it proves that the feature tests
   fail before, everything passes after, nothing regresses, there's no
   flakiness, and that mutated versions of the solution get caught. Watch the
   mutation scores."
4. **harbor**: "Then the official matrix: harbor lint, nop must score 0,
   oracle must score 1."

## 2:40 Look at one task (1 min)

```bash
tree tasks/click-response-files
```

```bash
cat tasks/click-response-files/instruction.md
```

```bash
cat tasks/click-response-files/task.toml
```

Point out: the instruction is the only thing the agent sees; it gives the
exact error messages; `base_commit`; the separate, network-less verifier;
the collect hook that ships the agent's diff to the verifier.

```bash
cat tasks/click-response-files/tests/test.sh
```

Point out: tests are restored from the base commit, a missing test counts as
failed, reward rule as in the spec.

## 3:40 Evidence (1 min)

```bash
cat evidence/REPORT.md
```

Show the Harbor matrix (all 0.0 / 1.0), the diversity table, mutation scores.

```bash
python scripts/verifier_scenarios.py
```

(or show `evidence/scenarios/RESULTS.md`): "A partial solution gets partial
credit. A regression gets zero. An agent that edits the existing tests to
hide its regression also gets zero."

## 4:40 Close (20 s)

Say: "Everything you saw is reproducible with one command and no API key.
With a key, `--llm anthropic` or `--llm gemini` generates new tasks through the same
validator. Details are in docs/TECHNICAL.md and docs/VALIDATION.md."
