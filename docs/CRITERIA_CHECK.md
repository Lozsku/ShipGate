# Requirement checklist (Participant Guide, Track 1)

Each requirement from the Innodata AI Hackathon participant guide, and where it is met.

| # | Requirement | Status | Where |
|---|---|---|---|
| 1 | Automated pipeline, not hand-crafted tasks | Met | `taskfactory/`, `python -m taskfactory run` |
| 2 | Feature development or behaviour changes only, no bug fixes | Met | 5 new features, see `tasks/*/instruction.md` |
| 3 | Tasks start from a real, unmodified commit where all tests pass | Met | Dockerfile fetches only `cf19179e...`; baseline 2434 passed, 0 failed (`evidence/REPORT.md`) |
| 4 | One of pallets/click, colinhacks/zod, open-source-parsers/jsoncpp | Met | pallets/click |
| 5 | Pipeline runs on a local clone at the chosen commit | Met | `.work/repo`, pinned by `prepare` |
| 6 | 5 substantively different tasks | Met | 5 subsystems; max code-region overlap 0.14 (`evidence/REPORT.md`, Diversity) |
| 7 | Recent, stable commit (release tag ideal) | Met | tag `8.5.1`, November 2026 |
| 8 | Full 40-character hash in `task.toml` under `base_commit` | Met | `[metadata] base_commit` in every `tasks/*/task.toml` |
| 9 | Generated features must not exist upstream | Met | git grep against upstream `main`, logged per candidate |
| 10 | Tasks use the repository's own language, dependencies and test runner | Met | Python, `pip install -e .`, pytest |
| 11 | Harbor 0.25.x | Met | Harbor 0.25.0, `requirements.txt` pins `harbor==0.25.*` |
| 12 | Package has instruction.md, solution/, tests/, environment/, task.toml | Met | every folder in `tasks/`; checked by `tests/test_pipeline.py` |
| 13 | solution/ is a code patch | Met | `solution/solution.patch` applied by `solve.sh` |
| 14 | tests/ has new feature tests, existing regression list, runners, fail_to_pass.json, pass_to_pass.json | Met | `tests/feature/`, `pass_to_pass.json`, `test.sh`, `grade.py`, `fail_to_pass.json` |
| 15 | task.toml has repository details, base commit, licensing | Met | `[metadata]` repository, repository_url, base_ref, base_commit, license |
| 16 | nop check gives 0.0 | Met | all 5 tasks (`evidence/harbor/summary.json`) |
| 17 | oracle check gives 1.0 | Met | all 5 tasks |
| 18 | Reward rule (any regression gives 0, else share of feature tests) | Met | `tests/grade.py`; partial-credit scenario scores 0.952 |
| 19 | No null rewards (environment crashes) | Met | 0 exceptions in all Harbor runs |
| 20 | Runnable source code with setup and run instructions | Met | `README.md` quick start |
| 21 | Sample outputs tagged to starting commits | Met | `tasks/`, each records `base_ref` and `base_commit` |
| 22 | Validation evidence: test logs, metrics, failure cases, manual fixes | Met | `evidence/`, `docs/VALIDATION.md` section 4 |
| 23 | Mutation testing (strongly recommended) | Met | scores 0.96 to 1.00, `evidence/validation/*/mutation.json` |
| 24 | Technical explanation: design, assumptions, reused components, models, variation strategy | Met | `docs/TECHNICAL.md` |
| 25 | Walkthrough demo video | Met | 3 minute terminal recording of a real clean run, submitted through the hackathon form; script in `docs/DEMO_SCRIPT.md` |
| 26 | Tests need no external network or real credentials | Met | verifier runs with `network_mode = "no-network"` |
| 27 | All tools and models declared | Met | `docs/TECHNICAL.md` section 7 |
| 28 | Presentation in the event template | Met | submitted through the hackathon form (team ShipGate) |
