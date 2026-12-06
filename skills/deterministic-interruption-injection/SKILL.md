---
name: deterministic-interruption-injection
version: 1.0.0
description: Techniques to trigger cancellation, timeouts and exceptions at a precise point without sleeps or races, so generated tests are deterministic.
stages: [strategy, test-generation, improvement]
priority: 9
applies_when:
  frameworks: [asyncio, anyio, trio]
  interruption_types: [cancellation, timeout, exception, early-close, disconnect]
---
# Deterministic interruption injection

Tests for interruption safety are only useful if they interrupt **at the intended point every
time**. Never rely on `sleep(0.01)` races or wall-clock timing.

## Techniques (the machine-readable catalogue is in `strategies.toml`)

- **pre-cancelled-scope** - cancel the scope *before* calling the operation, so its first
  checkpoint observes the cancellation:
  ```python
  with CancelScope() as scope:
      scope.cancel()
      with pytest.raises(get_cancelled_exc_class()):
          await obj.operation()
  ```
  Deterministic and backend-independent. Use it whenever the report says "already cancelled".
- **cancel-at-await-point** - block the operation at a known await using an `Event`/lock the
  test controls, then cancel the scope from the test task while the operation waits there.
  Use `wait_all_tasks_blocked()` (anyio.testing / trio.testing) instead of sleeping.
- **timeout-expiry** - `with move_on_after(0)` / `fail_after(0)` or a deadline that has already
  passed; equivalent to pre-cancellation but exercises timeout code paths.
- **exception-injection** - replace the I/O primitive with a stub (monkeypatch / `unittest.mock`)
  that raises at the N-th call; assert the original exception surfaces and cleanup ran.
- **early-close** - start iterating a stream/generator, then call `aclose()` before exhaustion.

## Rules
- After the interruption, assert **both** the resource invariant *and* the propagation invariant
  (did the caller see the cancellation/exception?).
- Prefer the repository's own backend parametrisation so the same test runs on asyncio and trio.
- A test must fail on the buggy code *because of the interruption*: verify the failure message
  mentions the invariant, not a typo or import error.
