We are building a benchmark of realistic feature-development tasks for {{REPO}}, starting from release {{BASE_REF}} (commit {{BASE_COMMIT}}).

Below is a map of the library's public surface.

<repo_profile>
{{PROFILE}}
</repo_profile>

Propose {{N}} candidate features. Hard requirements:

1. Each is a new feature or a change of existing behaviour that a maintainer could plausibly merge. No bug fixes, no refactors, no documentation-only work, nothing security-sensitive.
2. Each must NOT already exist in the project (not in this release and not on the upstream development branch). Name the new public identifiers it introduces in "new_symbols" so this can be checked mechanically.
3. The features must be substantively different from each other: different subsystems, different kinds of behaviour (parsing, validation, rendering, dispatch, I/O, ...). Renaming or re-parameterising the same idea does not count.
4. Each must be testable offline with the project's own test runner, in roughly 10 to 40 focused tests, without network access or credentials.
5. A strong engineer should need about 1 to 3 hours. Prefer features with several interacting rules and edge cases over one-line changes.

Return only JSON: a list of objects with these keys:
  "slug" (kebab-case, prefixed with "{{SLUG_PREFIX}}-"), "title", "subsystem" (one short label),
  "behaviour_kind" (one short label), "summary" (3 to 5 sentences), "new_symbols" (list of strings),
  "touched_modules" (list of repository paths), "difficulty" ("medium" or "hard").
