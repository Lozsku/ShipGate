Your previous attempt did not pass validation. The validator reported:

<validation_report>
{{REPORT}}
</validation_report>

<previous_instruction>
{{INSTRUCTION}}
</previous_instruction>

<previous_patch>
{{PATCH}}
</previous_patch>

<previous_tests>
{{TESTS}}
</previous_tests>

Fix the problem. Typical causes: the patch breaks an existing test (change the implementation, never the existing tests), a new test passes on the unmodified repository (it must fail there), the tests are too weak to notice deliberate bugs in the implementation (add assertions for the rules those mutants break), or the instruction does not specify something a test checks (specify it).

Answer with the same three tagged blocks: <instruction>...</instruction>, <patch>...</patch>, <tests>...</tests>.
