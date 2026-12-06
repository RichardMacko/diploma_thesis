# Experiment demo-anyio-2

- **Task:** `anyio-tempdir-cleanup-cancel` - TemporaryDirectory.cleanup() leaves the directory behind when the calling task is already cancelled
- **Upstream:** https://github.com/agronholm/anyio.git @ `623a4806211a`
- **Status:** agent-completed (416.2 s)
- **Model:** claude-code / claude-sonnet-5-5 - 6 calls, cost $0.2931
- **Executor:** docker asr-env:cc45a4b8df96
- **Framework:** 0.1.0 @ fc829d17a3 (uncommitted changes: yes)
- **Skills:** async-resource-lifecycle-analysis@1.0.0, deterministic-interruption-injection@1.0.0, interruption-safety-analysis@1.0.0, interruption-safety-repair-patterns@1.0.0, invariant-test-generation@1.0.0, regression-validation-review@1.0.0, test-evaluation-mutation@1.0.0

## Outcome (agent-side, real executions)

| Check | Result |
|---|---|
| Test reproduces bug on buggy snapshot | yes |
| Repair makes the test pass (stable) | yes |
| Mutation score of final test on repaired code | 1.0 ({'killed': 5, 'survived': 0, 'invalid': 0, 'claimed_equivalent': 0}) |
| Test improvement iterations accepted | 1 |
| Regression validation | clean |

## Analysis

- Trigger: **cancellation**, timing: **before**, resource: **temporary directory on disk (tempfile.TemporaryDirectory created via anyio.TemporaryDirectory)**
- Consequences: resource-released, cancellation-propagated
- Summary: TemporaryDirectory.cleanup() runs its worker-thread removal unshielded, so when the calling scope is already cancelled the level-triggered cancellation aborts the first await and the directory is never deleted, unlike __aexit__, which shields the same operation. A fix should shield the removal and still deliver the pending cancellation afterwards, which the test should verify as separate invariants (directory removed, cancellation propagated).

## Strategy selection

Rule-based candidates: `pre-cancelled-scope` (5), `timeout-expiry` (5), `cancel-at-await-point` (3), `early-close` (2), `exception-injection` (2)

Chosen: **pre-cancelled-scope** - The report says cleanup() is called when the calling scope is already cancelled, and the analysis classifies timing as 'before' (pre-cancelled). In anyio/trio cancellation is level-triggered, so the first unshielded checkpoint in cleanup(), the await on to_thread.run_sync(self._tempdir.cleanup), raises before the worker thread starts. Cancelling a CancelScope before calling cleanup() hits exactly that checkpoint every time. It needs no sleeps, events or monkeypatching, and it runs the same on asyncio and trio through the anyio_backend parametrisation. It also lets the test assert both separate invariants: the directory is removed (resource-released) and the cancellation still reaches the caller (cancellation-propagated). The __aexit__ path under the same conditions serves as a control.

- rejected `timeout-expiry`: move_on_after(0) is equivalent to pre-cancellation here, but it adds deadline handling that is irrelevant to the report, which is about cancellation of the calling scope. A plain CancelScope with an explicit cancel() is more direct. It also cannot use pytest.raises to check propagation, because move_on_after swallows the cancellation, so propagation would have to be checked indirectly via scope.cancelled_caught. It could serve as an optional secondary variant.
- rejected `cancel-at-await-point`: The defect is in the pre-cancelled case: the first checkpoint aborts before the thread work starts. Cancelling while blocked at the await targets a different timing. On asyncio, with the default abandon_on_cancel=False, run_sync waits for a running thread, so the directory would likely be removed and the test would not reproduce the bug. It also needs more orchestration (Event, wait_all_tasks_blocked) and is less deterministic.
- rejected `early-close`: cleanup() is not a stream or generator, so there is nothing to close early. The strategy does not match the trigger.
- rejected `exception-injection`: The trigger is cancellation, not an I/O error. Stubbing the removal to raise would exercise the original-exception-preserved path (ignore_cleanup_errors=False), which is a separate invariant and not the reported defect. It would not fail on the buggy code because of the interruption.

## Skill selection per stage

- **analysis**: interruption-safety-analysis@1.0.0, async-resource-lifecycle-analysis@1.0.0
- **strategy**: interruption-safety-analysis@1.0.0, deterministic-interruption-injection@1.0.0
- **test-generation**: deterministic-interruption-injection@1.0.0, invariant-test-generation@1.0.0
- **repair**: interruption-safety-repair-patterns@1.0.0
- **improvement**: deterministic-interruption-injection@1.0.0, test-evaluation-mutation@1.0.0, invariant-test-generation@1.0.0
- **review**: regression-validation-review@1.0.0

## Test generation

- attempt 1: accepted - fails on buggy code (assertion, exception) in 18 test(s)

## Repair

- attempt 1: validated

Rationale: TemporaryDirectory.cleanup() awaited to_thread.run_sync(self._tempdir.cleanup) unshielded, so in an already-cancelled scope the first checkpoint raised before the worker thread started and the directory stayed on disk. The fix wraps the call in CancelScope(shield=True), as __aexit__ does, so the removal always runs to completion. Afterwards it awaits checkpoint_if_cancelled() so the caller's pending cancellation is still delivered rather than swallowed. Errors from the underlying cleanup (ignore_cleanup_errors=False) propagate out of the shielded block unchanged, so they are not masked. On the normal path (no cancellation) the checkpoint is a no-op and the directory is removed as before. The shielded run_sync cannot hang because it is not cancellable and the thread work is short. The change is limited to cleanup(); __aexit__ is untouched since it propagates cancellation via the surrounding scope.

```diff
diff --git a/src/anyio/_core/_tempfile.py b/src/anyio/_core/_tempfile.py
index 90505db..56dda47 100644
--- a/src/anyio/_core/_tempfile.py
+++ b/src/anyio/_core/_tempfile.py
@@ -518,7 +518,10 @@ class TemporaryDirectory(Generic[AnyStr]):
 
     async def cleanup(self) -> None:
         if self._tempdir is not None:
-            await to_thread.run_sync(self._tempdir.cleanup)
+            with CancelScope(shield=True):
+                await to_thread.run_sync(self._tempdir.cleanup)
+
+            await checkpoint_if_cancelled()
 
 
 @overload
```

## Mutation-guided test improvement

Scope: {'src/anyio/_core/_tempfile.py': ['TemporaryDirectory.__aenter__', 'TemporaryDirectory.__aexit__', 'TemporaryDirectory.cleanup']}

| Version / iteration | Event | Mutation summary | Notes |
|---|---|---|---|
| 0 | initial | killed 4/5 |  |
| 1 | accepted | killed 5/5 | M05: test-gap |

| Mutant | Operator | Function | Status | Note |
|---|---|---|---|---|
| M01 | remove-shield | TemporaryDirectory.__aexit__ | killed |  |
| M02 | drop-cleanup-call | TemporaryDirectory.__aexit__ | killed |  |
| M03 | remove-shield | TemporaryDirectory.cleanup | killed |  |
| M04 | drop-cleanup-call | TemporaryDirectory.cleanup | killed |  |
| M05 | drop-cancel-checkpoint | TemporaryDirectory.cleanup | killed |  |

## Regression validation

- Selection: tests/test_tempfile.py
- Baseline: pass (92 passed) in 15.2s
- Repaired: pass (92 passed) in 15.3s
- Confirmed regressions: []
- Pre-existing failures: 0

## Review (model)

- Restored invariants: ['Resource release: TemporaryDirectory.cleanup() removes the directory on disk even when called inside an already-cancelled cancel scope (parity with __aexit__ / the async with exit path).', 'Cancellation is still delivered: after the shielded cleanup finishes, a pending cancellation is raised to the caller instead of being swallowed.', 'No hang: the shielded thread call is bounded by the cleanup work itself, and the tests ran under pytest-timeout without a timeout.']
- Mechanism: In TemporaryDirectory.cleanup(): `with CancelScope(shield=True): await to_thread.run_sync(self._tempdir.cleanup)` makes the thread-offloaded rmtree immune to the outer cancelled scope, so the first checkpoint inside run_sync no longer raises before the work is dispatched. The following `await checkpoint_if_cancelled()` re-raises the pending cancellation after the directory is removed. Both lines together restore the invariants. I cannot see the module's imports in the diff, so I assume `CancelScope` and `checkpoint_if_cancelled` are already imported in _tempfile.py (the passing test run on the repaired code suggests they are).
- Risk on normal path: Very low. Without cancellation, the shield scope is a no-op and checkpoint_if_cancelled() returns without yielding, so there is no extra scheduling point and no change in observable behaviour. The test test_cleanup_without_cancellation_removes_directory and the 92 existing tests in tests/test_tempfile.py pass identically before and after. Residual differences: (1) the thread call is now non-cancellable. If the outer scope is cancelled mid-cleanup, the caller waits for rmtree to finish (to_thread.run_sync defaults to abandon_on_cancel=False, so this was already the case for in-flight calls; the change only extends it to the already-cancelled case). (2) A slow or blocking cleanup (e.g. a network filesystem or locked files on Windows) can delay cancellation delivery or deadline expiry of the caller. (3) If self._tempdir.cleanup raises, the exception propagates from within the shield, so checkpoint_if_cancelled() is skipped and the pending cancellation is replaced by the OSError. This is acceptable but differs from the success path.
- Sibling paths: ['TemporaryDirectory.__aexit__ — the bug report and control test state it already removes the directory under cancellation, but the diff does not show how it does this. If it uses the same pattern, the two paths should be consistent or share a helper.', 'NamedTemporaryFile / SpooledTemporaryFile / TemporaryFile aclose() and __aexit__ paths: these also offload close/unlink to a thread and may have the same already-cancelled leak. They are not touched by the patch and not tested here.', 'TemporaryDirectory.__aenter__ is unaffected by this repair, as creating is not a release path.', "Other anyio async close/cleanup APIs that offload via to_thread.run_sync without a shield (e.g. file wrappers' aclose, Path-based cleanup helpers) may have the same defect."]
- Unverified: ['Only one backend is evidenced implicitly. The test run does not state whether it covered asyncio, asyncio with uvloop, and trio. Cancellation semantics differ (edge-triggered trio versus level-triggered anyio scope cancel on asyncio), so the test test_cleanup_when_already_cancelled_raises_cancellation_itself and the checkpoint_if_cancelled behaviour are unconfirmed on each backend.', "No Python version matrix is shown. Behaviour on asyncio's native cancellation (3.11+ uncancel() counts, task.cancelling()) versus older versions is untested.", 'Platform: only the sandbox environment is known. Windows, where open handles can make rmtree fail, is not covered, and the failure path where cleanup raises while shielded is not tested.', 'Mutation testing reports 5 of 5 killed, but only 5 mutants is a small sample. Whether it included removing checkpoint_if_cancelled() or the shield separately is not shown, so it does not prove each line is individually needed.', 'The exception-in-cleanup case, concurrent double cleanup(), and cleanup() after __aexit__ (where _tempdir may be already cleaned) are not tested.', 'The behaviour with nested shielded or deadline scopes, such as move_on_after around cleanup(), is not examined. The test suite does not show how an expired deadline interacts with the shield.', "Test flakiness evidence is 3 runs for the generated test on the buggy code and an unspecified 'stable' count on the repaired code. This is weak evidence about timing-dependent behaviour in thread offloading.", 'The upstream test suite only shows a pass/fail count (92 passed). Per-test outcomes were not provided, so I cannot confirm that cancellation-related existing tests exercised the patched function.']
- Confidence: medium

## Hidden evaluation (oracle; not visible to the agent)

Reference fix: `f6a15f617a2f` agronholm/anyio#1316

| Check | Result |
|---|---|
| Agent test on upstream buggy / fixed | detects-bug |
| Agent test vs. mutants of upstream fix | 3/3 killed |
| Hidden upstream tests vs. same mutants | 3/3 killed |
| Hidden upstream tests on agent repair | yes |
| Oracle sanity (hidden tests fail on buggy) | yes |
| Agent changed the same functions as upstream | yes |

| Upstream mutant | Operator | Function | Agent test | Hidden tests |
|---|---|---|---|---|
| U01 | remove-shield | TemporaryDirectory.cleanup | killed | killed |
| U02 | drop-cleanup-call | TemporaryDirectory.cleanup | killed | killed |
| U03 | drop-cancel-checkpoint | TemporaryDirectory.cleanup | killed | killed |

## Limitations of this run

- Mutation results cover only the implemented operators within the stated scope; survivors may be equivalent.
- Agent-side validation uses the agent's own repair as the 'fixed' version; ground truth is only in the hidden evaluation.
- Results of a single run with a stochastic model; repeat runs before drawing conclusions.
