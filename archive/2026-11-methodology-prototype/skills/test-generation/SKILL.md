---
name: test-generation
description: Design and generate focused behavioral or regression tests from permitted requirements and repository conventions.
---
# Test Generation

1. Establish expected behavior from permitted task statements, public documentation, API contracts, callers, or other independent evidence. Mark unresolved ambiguity.
2. Inspect nearby tests, fixtures, helpers, and conventions; choose the smallest test location and scope that expresses the behavior.
3. Prefer observable behavior and meaningful boundaries over mirroring implementation details.
4. Keep newly generated tests identifiable from pre-existing tests and production changes when the experiment measures their contribution.
5. Run the test on the unmodified buggy baseline when possible. Record whether it fails for the intended reason; distinguish setup errors, flaky behavior, and unrelated failures.
6. Run it after repair. Inspect for brittleness, overfitting, hidden assumptions, and whether the test would reject plausible correct implementations.
7. Report the behavioral claim, evidence for that claim, commands/results, and limitations. A failing test alone does not establish a correct specification.
