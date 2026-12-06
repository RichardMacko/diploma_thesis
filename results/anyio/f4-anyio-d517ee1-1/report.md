# Experiment f4-anyio-d517ee1-1

- **Task:** `anyio-d517ee1` - Cancelled waiters can leave anyio Lock and Semaphore in an inconsistent state on asyncio
- **Upstream:** https://github.com/agronholm/anyio.git @ `d517ee1d4108`
- **Status:** agent-completed (1758.3 s)
- **Model:** claude-code / claude-sonnet-5-5 - 7 calls, cost $0.9811
- **Executor:** docker asr-env:0da02dc46da8
- **Framework:** 0.1.0 @ 9efa14ea51 (uncommitted changes: yes)
- **Skills:** async-resource-lifecycle-analysis@1.0.0, deterministic-interruption-injection@1.0.0, interruption-safety-analysis@1.0.0, interruption-safety-repair-patterns@1.0.0, invariant-test-generation@1.0.0, regression-validation-review@1.0.0, test-evaluation-mutation@1.0.0

## Outcome (agent-side, real executions)

| Check | Result |
|---|---|
| Test reproduces bug on buggy snapshot | yes |
| Repair makes the test pass (stable) | yes |
| Mutation score of final test on repaired code | 1.0 ({'killed': 16, 'survived': 0, 'invalid': 0, 'claimed_equivalent': 0}) |
| Test improvement iterations accepted | 1 |
| Regression validation | clean |

## Analysis

- Trigger: **cancellation**, timing: **during**, resource: **Waiter registration (the _waiters deque) and ownership/value hand-off in the asyncio Lock and Semaphore**
- Consequences: state-consistent, no-hang
- Summary: On asyncio, Lock and Semaphore leave cancelled waiters in `_waiters` until the cancelled task runs its handler, while `release()` skips them and the `acquire()` fast-path checks, `acquire_nowait()` (Lock) and `statistics()` still count them. This can leave a primitive that looks free but blocks later acquirers forever and report phantom waiters in `tasks_waiting`, a gap that does not exist on trio.

## Strategy selection

Rule-based candidates: `timeout-expiry` (5), `cancel-at-await-point` (4), `pre-cancelled-scope` (4), `early-close` (3), `exception-injection` (3)

Chosen: **cancel-at-await-point** - The defect only exists while waiters are queued in `_waiters` behind a held primitive, and they are cancelled while parked at the `await fut` inside Lock.acquire / Semaphore.acquire. The test therefore has to create real contention, park N waiters at that await, and cancel them from the test task. The reproduction window is the gap between the cancel and the cancelled tasks running their `except CancelledError` handlers. Within that gap, release() and a new acquire() are issued with no intervening checkpoint. `wait_all_tasks_blocked()` makes the parking deterministic without sleeps. Pre-cancelled and expired-deadline scopes never queue a waiter behind a holder, so they cannot reach the stale-entry state. Because asyncio delivers scope cancellation via the event loop (call_soon), the exact moment the futures become cancelled relative to the release() is a hypothesis. The test should include both orderings (release before the cancel is delivered, and release after a single checkpoint) rather than assume one.

- rejected `timeout-expiry`: Ranked highest by the framework, but `move_on_after(0)` / `fail_after(0)` is equivalent to pre-cancellation. The operation is interrupted at its first checkpoint, before any waiter is queued behind a holder. It never produces the stale-waiter state (cancelled future still in `_waiters` while the primitive is released), so it would pass on the buggy code. It also provides no way to interleave release() / acquire() between the cancel and the handler.
- rejected `pre-cancelled-scope`: Same problem as timeout-expiry: it exercises the uncontended fast path, which the facts say already cleans up correctly. It cannot create the contended queue state that triggers the bug.
- rejected `early-close`: Lock and Semaphore acquisition has no generator or stream to close early. The trigger is task cancellation, not aclose().
- rejected `exception-injection`: The bug is not an I/O error or callback exception. It is a cancellation-ordering issue in the waiter bookkeeping, and stubbing a primitive would not reproduce the real `_waiters` interleaving.

## Skill selection per stage

- **analysis**: interruption-safety-analysis@1.0.0, async-resource-lifecycle-analysis@1.0.0
- **strategy**: interruption-safety-analysis@1.0.0, deterministic-interruption-injection@1.0.0
- **test-generation**: deterministic-interruption-injection@1.0.0, invariant-test-generation@1.0.0
- **repair**: interruption-safety-repair-patterns@1.0.0
- **improvement**: deterministic-interruption-injection@1.0.0, test-evaluation-mutation@1.0.0, invariant-test-generation@1.0.0
- **review**: regression-validation-review@1.0.0

## Test generation

- attempt 1: accepted - fails on buggy code (assertion) in 12 test(s)

## Repair

- attempt 1: validated

Rationale: A cancelled waiter's future is cancelled immediately, but its entry stays in `_waiters` until its task runs the `except CancelledError` handler. `release()` already skips such entries, so the primitive can look free while stale entries remain. The `acquire()` fast-path checks (`not self._waiters`) then treat those stale entries as live waiters. A new acquirer therefore parks on a free primitive and nobody wakes it. `statistics()` also counts the stale entries as waiting. The fix adds a `_has_live_waiters()` helper to Lock and Semaphore that ignores cancelled futures. It is used in `Lock.acquire`, `Lock.acquire_nowait` and `Semaphore.acquire`, and `statistics()` now counts only live waiters. The cancelled task's own handler still removes its stale entry. `CancelledError` is still re-raised, FIFO order is preserved, and the hand-off logic is unchanged.

```diff
diff --git a/src/anyio/_backends/_asyncio.py b/src/anyio/_backends/_asyncio.py
index ee16480..d818e79 100644
--- a/src/anyio/_backends/_asyncio.py
+++ b/src/anyio/_backends/_asyncio.py
@@ -1856,7 +1856,7 @@ class Lock(BaseLock):
 
     async def acquire(self) -> None:
         task = cast(asyncio.Task, current_task())
-        if self._owner_task is None and not self._waiters:
+        if self._owner_task is None and not self._has_live_waiters():
             await AsyncIOBackend.checkpoint_if_cancelled()
             self._owner_task = task
 
@@ -1890,7 +1890,7 @@ class Lock(BaseLock):
 
     def acquire_nowait(self) -> None:
         task = cast(asyncio.Task, current_task())
-        if self._owner_task is None and not self._waiters:
+        if self._owner_task is None and not self._has_live_waiters():
             self._owner_task = task
             return
 
@@ -1899,6 +1899,9 @@ class Lock(BaseLock):
 
         raise WouldBlock
 
+    def _has_live_waiters(self) -> bool:
+        return any(not fut.cancelled() for _, fut in self._waiters)
+
     def locked(self) -> bool:
         return self._owner_task is not None
 
@@ -1916,7 +1919,11 @@ class Lock(BaseLock):
 
     def statistics(self) -> LockStatistics:
         task_info = AsyncIOTaskInfo(self._owner_task) if self._owner_task else None
-        return LockStatistics(self.locked(), task_info, len(self._waiters))
+        return LockStatistics(
+            self.locked(),
+            task_info,
+            sum(1 for _, fut in self._waiters if not fut.cancelled()),
+        )
 
 
 class Semaphore(BaseSemaphore):
@@ -1945,7 +1952,7 @@ class Semaphore(BaseSemaphore):
         self._waiters: deque[asyncio.Future[None]] = deque()
 
     async def acquire(self) -> None:
-        if self._value > 0 and not self._waiters:
+        if self._value > 0 and not self._has_live_waiters():
             await AsyncIOBackend.checkpoint_if_cancelled()
             self._value -= 1
 
@@ -1990,6 +1997,9 @@ class Semaphore(BaseSemaphore):
 
         self._value += 1
 
+    def _has_live_waiters(self) -> bool:
+        return any(not fut.cancelled() for fut in self._waiters)
+
     @property
     def value(self) -> int:
         return self._value
@@ -1999,7 +2009,9 @@ class Semaphore(BaseSemaphore):
         return self._max_value
 
     def statistics(self) -> SemaphoreStatistics:
-        return SemaphoreStatistics(len(self._waiters))
+        return SemaphoreStatistics(
+            sum(1 for fut in self._waiters if not fut.cancelled())
+        )
 
 
 class CapacityLimiter(BaseCapacityLimiter):
```

## Mutation-guided test improvement

Scope: {'src/anyio/_backends/_asyncio.py': ['Lock._has_live_waiters', 'Lock.acquire', 'Lock.acquire_nowait', 'Lock.release', 'Lock.statistics', 'Lock.statistics / Semaphore.statistics', 'Semaphore._has_live_waiters', 'Semaphore.acquire', 'Semaphore.release', 'Semaphore.statistics']}

| Version / iteration | Event | Mutation summary | Notes |
|---|---|---|---|
| 0 | initial | killed 4/16 |  |
| 1 | rejected | killed None/0 | does not pass reliably on repaired code: ['fail', 'fail', 'fail'] |
| 2 | accepted | killed 16/16 | M01: test-gap, M02: test-gap, M03: test-gap, M04: test-gap, M05: test-gap, M06: test-gap, M09: test-gap, M10: test-gap, M11: test-gap, M12: test-gap, M13: test-gap, M14: test-gap |

| Mutant | Operator | Function | Status | Note |
|---|---|---|---|---|
| M01 | drop-cancel-checkpoint | Lock.acquire | killed |  |
| M02 | drop-cancel-checkpoint | Lock.acquire | killed |  |
| M03 | drop-cleanup-call | Lock.acquire | killed |  |
| M04 | swallow-cancellation | Lock.acquire | killed |  |
| M05 | drop-cleanup-call | Lock.acquire | killed |  |
| M06 | drop-cleanup-call | Lock.acquire | killed |  |
| M07 | swallow-cancellation | Lock.acquire | killed |  |
| M08 | drop-cleanup-call | Lock.acquire | killed |  |
| M09 | drop-cancel-checkpoint | Semaphore.acquire | killed |  |
| M10 | drop-cancel-checkpoint | Semaphore.acquire | killed |  |
| M11 | drop-cleanup-call | Semaphore.acquire | killed |  |
| M12 | swallow-cancellation | Semaphore.acquire | killed |  |
| M13 | drop-cleanup-call | Semaphore.acquire | killed |  |
| M14 | drop-cleanup-call | Semaphore.acquire | killed |  |
| M15 | swallow-cancellation | Semaphore.acquire | killed |  |
| M16 | drop-cleanup-call | Semaphore.release | killed |  |

## Regression validation

- Selection: tests/test_synchronization.py
- Baseline: pass (235 passed) in 38.9s
- Repaired: pass (235 passed) in 36.0s
- Confirmed regressions: []
- Pre-existing failures: 0

## Review (model)

- Restored invariants: ['no-hang: acquire()/acquire_nowait() on a free Lock or Semaphore no longer blocks or raises WouldBlock just because only cancelled, not-yet-removed waiter entries sit in the queue', 'state-consistent: statistics().tasks_waiting counts only live (non-cancelled) waiters, so it is 0 once all waiters are cancelled', 'Indirectly: a free primitive stays free and usable after waiters are cancelled (checked by the _is_free assertions in the tests)']
- Mechanism: The patch adds _has_live_waiters() (any(not fut.cancelled() ...)) and uses it in place of `not self._waiters` in the fast-path conditions of Lock.acquire, Lock.acquire_nowait and Semaphore.acquire. Lock.statistics() and Semaphore.statistics() now count only waiters whose future is not cancelled. The cancellation handlers and release() are not modified, so this is a read-side filter. Stale entries stay in the deque until the cancelled task runs its handler. The fix works only because every read site skips them.
- Risk on normal path: Low for semantics. With no cancelled futures, any(not fut.cancelled()) is equivalent to `bool(self._waiters)`, and the statistics count equals len(). Hand-off futures that are done with a result are not cancelled, so they still count as live, as before. The cost changes: the truthiness check was O(1) and is now O(n) in the number of waiters on each acquire attempt, and statistics() is O(n). The cost is negligible for small queues but could matter under heavy contention. A new acquirer may now jump ahead of cancelled entries that have not yet been removed. This is harmless, since those waiters are dead.
- Sibling paths: ['Lock.release() and Semaphore.release() are not in the diff. I cannot see their code. If they pick waiters[0] or popleft() and call fut.set_result(None) without checking cancelled(), a head waiter cancelled natively via task.cancel() (which cancels the awaited future immediately) before release would give InvalidStateError or a lost wake-up. The generated tests avoid this case. The anyio scope.cancel() path delivers task.cancel() later, and the native test cancels only after release.', "The cancellation handlers in Lock.acquire and Semaphore.acquire (token/future removal and the 'release if already handed off' logic) are unchanged. A Semaphore handler that releases on fut.done() would also fire for a cancelled future. I cannot verify from the diff that this does not over-increment the value.", 'CapacityLimiter (asyncio) keeps its own waiter bookkeeping (borrower-to-future), and its statistics and acquire paths may have the same stale cancelled-waiter symptom. It was not touched.', 'Condition and Event are built on or near these primitives. They were not examined.', 'Any other place that reads len(self._waiters) or truthiness of the waiter queue (e.g. Lock.locked-like checks, debug or repr code) was not updated.']
- Unverified: ["Only the asyncio backend was exercised. Trio was not tested, and the tests' _require_asyncio helper skips asyncio-only scenarios on other backends. The uvloop event loop was not tested.", 'Python versions and platforms: only one environment appears to have been run. Differences in task.cancel() or uncancel semantics between Python versions (3.11+ vs older) are not covered.', 'The release()-with-already-cancelled-head-waiter path (native cancel before release) is not tested, so a possible InvalidStateError or lost wake-up is unverified either way.', 'The mutation score of 1.0 covers only 16 mutants and measures the generated test against this patch. It does not show the absence of other defects.', "The test test_cancel_after_handoff_passes_ownership_to_next_waiter has a loop that always breaks after one iteration and a weak final disjunction (`cancelled_caught or 'w0' in order`). Its coverage is weaker than its structure suggests.", 'No concurrency stress or fairness test under many waiters was run. Preserved FIFO order is checked only for 4 waiters with one cancellation.', 'Existing tests (235 passing) show no regression in tests/test_synchronization.py but are not proof of correctness. Nothing was measured for the added O(n) cost.']
- Confidence: medium

## Hidden evaluation (oracle; not visible to the agent)

Reference fix: `f8b9f011e548` agronholm/anyio#1145

| Check | Result |
|---|---|
| Agent test on upstream buggy / fixed | detects-bug |
| Agent test vs. mutants of upstream fix | 12/14 killed |
| Hidden upstream tests vs. same mutants | 0/14 killed |
| Hidden upstream tests on agent repair | yes |
| Oracle sanity (hidden tests fail on buggy) | yes |
| Agent changed the same functions as upstream | no |

| Upstream mutant | Operator | Function | Agent test | Hidden tests |
|---|---|---|---|---|
| U01 | drop-cancel-checkpoint | Lock.acquire | killed | survived |
| U02 | drop-cancel-checkpoint | Lock.acquire | killed | survived |
| U03 | drop-cleanup-call | Lock.acquire | killed | survived |
| U04 | swallow-cancellation | Lock.acquire | killed | survived |
| U05 | drop-cleanup-call | Lock.acquire | survived | survived |
| U06 | drop-cleanup-call | Lock.acquire | killed | survived |
| U07 | swallow-cancellation | Lock.acquire | killed | survived |
| U08 | drop-cancel-checkpoint | Semaphore.acquire | killed | survived |
| U09 | drop-cancel-checkpoint | Semaphore.acquire | killed | survived |
| U10 | drop-cleanup-call | Semaphore.acquire | killed | survived |
| U11 | swallow-cancellation | Semaphore.acquire | killed | survived |
| U12 | drop-cleanup-call | Semaphore.acquire | survived | survived |
| U13 | drop-cleanup-call | Semaphore.acquire | killed | survived |
| U14 | swallow-cancellation | Semaphore.acquire | killed | survived |

## Limitations of this run

- Mutation results cover only the implemented operators within the stated scope; survivors may be equivalent.
- Agent-side validation uses the agent's own repair as the 'fixed' version; ground truth is only in the hidden evaluation.
- Results of a single run with a stochastic model; repeat runs before drawing conclusions.
