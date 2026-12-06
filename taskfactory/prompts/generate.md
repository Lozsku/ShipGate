Implement the following feature for {{REPO}} at release {{BASE_REF}} (commit {{BASE_COMMIT}}).

<feature>
{{FEATURE}}
</feature>

Relevant current source files:

{{SOURCES}}

Produce three artifacts.

1. <instruction> A complete requirements document in Markdown for an engineer who only sees the repository at /app and this document. State the public API, every rule, every error message verbatim, edge cases and interactions with existing features, so that a correct implementation is fully determined. Do not mention test files or test names. Say that existing behaviour and the existing test suite must keep working. </instruction>
2. <patch> A unified diff, applicable with `git apply` at the repository root, that implements the feature. Only touch files under {{SOURCE_DIR}}. Keep import-time dependencies of the package unchanged (import new standard library modules lazily if the project restricts them). </patch>
3. <tests> One new pytest module named {{TEST_FILE}} that checks the behaviour in the instruction: happy paths, every error message, edge cases and interactions. Tests must fail on the unmodified repository and pass with your patch, must be deterministic and must not use the network. Use only the public API described in the instruction. </tests>

Answer with exactly these three tagged blocks: <instruction>...</instruction>, <patch>...</patch>, <tests>...</tests>.
