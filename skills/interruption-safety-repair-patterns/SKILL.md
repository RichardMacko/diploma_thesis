---
name: interruption-safety-repair-patterns
version: 1.0.0
description: Minimal, idiomatic repair patterns for interruption-safety bugs in asyncio/anyio/trio code, with the invariants each pattern must preserve.
stages: [repair]
priority: 10
applies_when:
  frameworks: [asyncio, anyio, trio]
---
# Interruption-safety repair patterns

Make the **smallest** change that restores the violated invariant without breaking the others.
Prefer the idioms the repository already uses elsewhere (look for a sibling method that is
already correct and mirror it - but check whether the sibling is itself complete).

## Patterns
1. **Shielded cleanup + deliver pending cancellation (anyio/trio)**
   ```python
   with CancelScope(shield=True):
       await release()            # cleanup cannot be aborted half-way
   await checkpoint_if_cancelled()  # the caller still observes its cancellation
   ```
   The second line matters whenever the method is *not* an `__aexit__` that is about to
   propagate the cancellation anyway: without it, a cancelled caller continues as if nothing
   happened.
2. **Release in `finally`, catching `BaseException` where needed**
   ```python
   try:
       ...
   except BaseException:
       conn.mark_broken()   # cancellation is a BaseException
       raise
   finally:
       pool.release(conn)
   ```
3. **asyncio: re-raise `CancelledError`**; if work must finish, shield it
   (`await asyncio.shield(fut)`) and re-raise after.
4. **Preserve the original exception**: perform cleanup in `finally`/`except` without letting a
   cleanup error replace the original (use `contextlib.suppress` only for cleanup errors that
   are documented as harmless, or chain explicitly).
5. **Do not convert cancellation into a return value** or log-and-continue.

## Review checklist
- Does the repaired path still propagate cancellation/exceptions to the caller?
- Is every await inside cleanup either shielded or safe to abort?
- Is the change limited to the affected function(s)? No unrelated refactoring.
- Would the change compile and import on all supported Python versions of the project?
