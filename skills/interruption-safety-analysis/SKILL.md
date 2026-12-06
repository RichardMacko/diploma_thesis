---
name: interruption-safety-analysis
version: 1.0.0
description: Classify an interruption-safety bug report into trigger, affected resource, violated invariant and expected observable behaviour.
stages: [analysis, strategy]
priority: 10
applies_when:
  frameworks: [asyncio, anyio, trio]
  keywords: [cancel, cancelled, cancellation, timeout, interrupt, disconnect, close, aclose, leak, hang, shield, abort]
---
# Interruption-safety analysis

An *interruption-safety bug* is a defect where an operation that is interrupted - by
cancellation, timeout, an exception from I/O, a disconnect, or an early `close()`/`aclose()` -
leaves the program in a state that violates an invariant that holds on the normal path.

## Classify the report along four axes

1. **Trigger** (how the operation is interrupted)
   - `cancellation`: the task/cancel scope is cancelled (before the call = *pre-cancelled*, or while
     it waits at an `await` = *cancelled at await point*)
   - `timeout`: `move_on_after`/`fail_after`/`asyncio.timeout`/`wait_for` expires
   - `exception`: an exception is raised by I/O or a callback in the middle of the operation
   - `early-close`: the consumer closes a generator/stream/connection before it is exhausted
   - `disconnect`: the peer goes away
2. **Resource** whose lifecycle is broken: file/dir, socket/connection, lock/semaphore,
   pool slot, transaction, task/thread, buffer/stream state, registration in a container.
3. **Consequence** (which invariant is violated)
   - `resource-released`: the resource leaks (file left on disk, connection not returned)
   - `state-consistent`: object left half-updated or reusable in a corrupt state
   - `cancellation-propagated`: cancellation is swallowed or delivered too early/late
   - `original-exception-preserved`: the original error is masked by a cleanup error
   - `no-hang`: the operation or a later one blocks forever
4. **Timing**: is the interruption *before* the operation starts, *during* an await inside it,
   or *during cleanup* (the most fragile case: cleanup itself awaits and is interrupted).

## Level-triggered vs edge-triggered cancellation

- In **anyio/trio**, cancellation is *level-triggered*: inside a cancelled scope **every**
  unshielded checkpoint raises again. A cleanup that awaits without `CancelScope(shield=True)`
  is aborted at its first await, so cleanup is silently skipped.
- In **asyncio**, cancellation is *edge-triggered*: `CancelledError` is delivered once; code
  that catches it and continues swallows the cancellation unless it re-raises or calls
  `uncancel()` deliberately.
- A correct shielded cleanup in anyio must still *deliver* the pending cancellation after the
  shielded block (e.g. `await checkpoint_if_cancelled()`); otherwise the caller continues as if
  it had not been cancelled. Treat "resource released" and "cancellation still propagated" as
  two separate invariants - fixes often satisfy only the first.

## Output discipline

State facts you can see in the code separately from hypotheses. Name the exact function(s)
where the interruption takes effect and the `await` points involved. Never assume the fix.
