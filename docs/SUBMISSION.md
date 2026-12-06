# Submission text (copy into the hack2skill form)

**Track:** Track 1, Coding Task Factory

**Team / project name:** ShipGate

**Team leader:** Harsha Vardhan Somisetty

**Repository used:** pallets/click, release 8.5.1, commit
cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

## One-line summary

A pipeline that turns pallets/click into validated Harbor feature-development
tasks: the model proposes features, specs, patches and tests, and execution in
Docker decides what ships.

## Short description

Our factory pins click at release 8.5.1, verifies that all 2,434 existing
tests pass, then has a model propose candidate features. Candidates are
filtered mechanically: any feature whose identifiers already exist on upstream
main is rejected (checked with git grep), and each accepted task must cover a
different subsystem and kind of behaviour. For each feature the model writes
an instruction, a reference patch and tests. The pipeline then proves the task
in Docker: feature tests fail on the base commit, everything passes with the
patch, no existing test regresses, results are stable across reruns, and the
tests kill at least 70% of deliberately broken variants of the solution
(mutation testing). fail_to_pass and pass_to_pass are computed from real test
outcomes. Valid tasks are packaged for Harbor 0.25 with a separate, network-less
verifier that receives the agent's diff as an artifact and restores the original
tests, so tampering cannot raise the reward.

## Results

- 5 tasks, all `harbor lint` clean, nop = 0.0 and oracle = 1.0 on every task
- Tasks: command aliases, Duration parameter type, requires/conflicts_with
  option constraints, @file response files, named help sections
- 13 to 42 fail_to_pass tests per task; 2,434+ pass_to_pass tests per task
- Mutation scores 0.96 to 1.00 after one hardening iteration (from 0.76)
- Adversarial checks through Harbor: partial solution 0.95, regression 0.0,
  test tampering 0.0
- One command reproduces everything without an API key:
  `python -m taskfactory run`

## Models and tools

Claude (Anthropic) through Claude Code, for pipeline development and for the
recorded generations in `cache/`. Live mode calls the Anthropic Messages API
or the Google Gemini API, chosen with `--llm anthropic` or `--llm gemini`.
Harbor 0.25.0, Docker, git, pytest 8.4.1, Python standard library.

## Links to fill in

- Repository: https://github.com/Lozsku/ShipGate
- Demo video: <your video URL>
