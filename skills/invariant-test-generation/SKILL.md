---
name: invariant-test-generation
version: 1.0.0
description: Write regression tests whose assertions state interruption-safety invariants explicitly, follow repository conventions, and fail for the right reason on buggy code.
stages: [test-generation, improvement]
priority: 9
applies_when:
  frameworks: [asyncio, anyio, trio]
---
# Test generation with invariant-based assertions

A good interruption-safety test has three parts: **arrange** a real resource, **interrupt**
deterministically (see `deterministic-interruption-injection`), **assert invariants**.

## Invariants (catalogue in `invariants.toml`)
Assert every invariant that the bug report and lifecycle map make relevant - not only the one
the report mentions:
- `resource-released` - e.g. `assert not path.exists()`, pool size restored, lock not held.
- `cancellation-propagated` - the caller observes the cancellation:
  `with pytest.raises(get_cancelled_exc_class())` (anyio) / `pytest.raises(asyncio.CancelledError)`.
- `state-consistent` - the object can be used again or reports itself closed; no half state.
- `original-exception-preserved` - `pytest.raises(OriginalError)`; cleanup errors don't mask it.
- `no-hang` - bounded by the repository's timeout mechanism (`pytest-timeout`) - never by sleeps.

## Rules
1. Follow the conventions of the existing tests (imports from the public package, class grouping,
   backend parametrisation via the project's pytest plugin; no `@pytest.mark.asyncio` if the
   project uses anyio's plugin).
2. One behaviour per test function; name it after the scenario
   (`test_cleanup_when_already_cancelled_removes_directory`).
3. Assertion messages: say which invariant failed (`assert not p.exists(), "directory leaked"`).
4. Do not assert on private attributes unless no public observation exists; say so in a comment.
5. No network, no sleeps, no reliance on ordering of unrelated tasks.
6. The file must be self-contained: all imports present, no fixtures that don't exist.
7. When asked to improve a test, keep every assertion that already detects the bug; add, don't
   replace, unless an assertion is wrong.
