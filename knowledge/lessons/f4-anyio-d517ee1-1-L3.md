---
id: f4-anyio-d517ee1-1-L3
run: f4-anyio-d517ee1-1
task: anyio-d517ee1
skill: test-evaluation-mutation
skill_version: 1.0.0
kind: success
code: refinement-accepted
stage: improvement
confidence: observed
source: improvement
recurrence: 5
created: 2026-12-07T21:17:52+00:00
status: open
seen_in: [20261207T173622Z-anyio-c237c32-L2, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, f6-anyio-f6a15f6-713c98-1-L1]
---
# Survivor-driven refinement killed ['M01', 'M02', 'M03', 'M04', 'M05', 'M06', 'M09', 'M10', 'M11', 'M12', 'M13', 'M14']

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- strategies ['assert-cancellation-propagated', 'assert-resource-released']
- M01 (test-gap): The existing tests never call acquire() on a free Lock from an already-cancelled scope. Without checkpoint_if_cancelled() the call succeeds, takes the lock and swallows the pending cancellation. A pre-cancelled-scope test that expects the cancellation exception and a free lock kills it.
- M02 (test-gap): Removing the shielded checkpoint also removes the only point where a cancellation can arrive after the owner has been set (fast_acquire=False). No test injects a CancelledError there. A stub that raises CancelledError from cancel_shielded_checkpoint() makes acquire() return normally under the mutant, so the pytest.raises fails.
- M03 (test-gap): The release() in the except branch of the shielded checkpoint is only reachable when CancelledError is raised after the owner was set. With the injected CancelledError, the mutant leaves the lock held by the task whose acquire() was cancelled.
- M04 (test-gap): Swallowing the CancelledError after release() is only observable if the cancellation is raised inside the shielded checkpoint. With the injected CancelledError, acquire() returns normally and pytest.raises fails.
- M05 (test-gap): anyio scope cancellation does not cancel a task whose waiter future is already done, so the existing tests never hit the handler with the item still queued and not cancelled. A native task.cancel() right after the hand-off does reach it. Without the remove, release() in the handler picks the stale item and calls set_result a second time (InvalidStateError), so the next waiter is never woken.
- M06 (test-gap): Same unreachable scenario: a waiter that has been handed the lock and is then cancelled natively. Without the release(), ownership stays with the dead task and the next waiter hangs.
- M09 (test-gap): Same as M01 for Semaphore: acquiring in a pre-cancelled scope must raise and must not consume a slot. The mutant acquires silently and swallows the cancellation.
- M10 (test-gap): Same as M02 for Semaphore: the injected CancelledError in the shielded checkpoint is never reached because the checkpoint call is gone, so acquire() returns normally.
- M11 (test-gap): Same as M03 for Semaphore: with the injected CancelledError the mutant does not give the slot back, so value stays 0.
- M12 (test-gap): Same as M04 for Semaphore: the cancellation is swallowed when it is raised inside the shielded checkpoint.
- M13 (test-gap): In the mutant the except block never calls release(). That only matters when the future was already resolved by a hand-off (release() has already removed it) and the waiter is then cancelled natively. The next waiter is then never woken. The native-cancel-after-hand-off test covers this.
- M14 (test-gap): Dropping release() in the ValueError branch loses the hand-off when a waiter that was already handed the slot is cancelled. The next waiter hangs and the semaphore slot is leaked.

## Recurrence

The same finding was recorded for this skill in 4 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L2, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, f6-anyio-f6a15f6-713c98-1-L1.

## Candidate generalisation

Keep this operator->strategy mapping.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
