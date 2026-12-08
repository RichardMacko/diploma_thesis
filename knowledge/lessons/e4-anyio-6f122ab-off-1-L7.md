---
id: e4-anyio-6f122ab-off-1-L7
run: e4-anyio-6f122ab-off-1
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: reflection-try-first
code: reflection:test-generation:for-wakeup-versus-cancel-races-cancel-on
stage: test-generation
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T16:54:20+00:00
status: open
stages: test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: try-first
---
# For wakeup-versus-cancel races, cancel one waiter's own scope and trigger the wakeup with no await in between

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F13] Chosen strategy cancel-at-await-point; rationale: The bug needs a waiter that is already queued and suspended at `await event.wait()`, then cancelled and selected by notify(1) before it resumes. Only this strategy can place the interruption there. By the code, calling scope_a.cancel() and then co...
- [F14] Rejected strategy timeout-expiry: With an already-expired deadline, checkpoint_if_cancelled() at the start of wait() raises before the event is queued or the lock released. No notification can be assigned to that waiter. A future deadline would make the ordering against notify() depend on timing.
- [F15] Rejected strategy pre-cancelled-scope: It has the same problem: wait() raises at its initial checkpoint, so A never enters _waiters and the lost-notification path is never executed.
- [F18] Agent's skill feedback (deterministic-interruption-injection, cancel-at-await-point technique and template): The template cancels the whole task group and then releases the blocked operation. A race between cancellation and a wake-up needs only one of several waiters cancelled, with the wake-up i...
- [F19] Agent's skill feedback (deterministic-interruption-injection, timeout-expiry strategy (catalogue timing match and ranking)): It was ranked first as matching timing 'during', but an already-expired deadline is equivalent to pre-cancellation. It is observed at the first checkpoint and cannot interr...
- [F20] Test generation attempt 1: rejected - the test fails, but not because the invariant is violated: tests/test_asr_generated.py::TestConditionCancelledWaiterNotification::test_notify_forwarded_when_selected_waiter_is_cancelled[asyncio]: the failing assertion (line 91: assert b_woke_after_notify, () ...
- [F21] Test generation attempt 2: accepted - fails on buggy code (assertion) in 4 test(s)
- [F22] First accepted test (excerpt): """ Reproducer: Condition.wait() loses a notification if the notified waiter is cancelled. The scope is cancelled first and notify(1) is called right after it, with no await in between. Waiter A is therefore still queued, is selected by notify(1), and then leaves wa...
- [F47] Hidden evaluation: agent test on upstream buggy/fixed: detects-bug; hidden reference tests pass on the agent's repair: True; agent changed the same functions as the reference fix: True; reference tests fail on the buggy and pass on the fixed version: True
- corrects an earlier belief of the run: The ordering was an unrun hypothesis at analysis and strategy time (F3, F4, F13); execution and the hidden evaluation later showed that the test detects the bug (F21, F47). The record does not state behaviour per backend (F32).
- graded observed: cites facts of the run that show it

## Candidate generalisation

Queue at least two waiters in a known order using wait_all_tasks_blocked(), give the target its own CancelScope, then cancel it and issue the wakeup back to back. Record the other waiters' state before cancelling the task group for cleanup, rather than using the template that cancels the whole group. Do not use an expired deadline or a pre-cancelled scope for this window, because the operation can raise at its entry checkpoint before it is ever queued. State the expected invariant in the failing assertion's message, since a first attempt here was rejected when its failing assertion named none of the expected invariants. Applies when: A notification, permit or item is assigned to one particular queued waiter, which may be cancelled before it resumes.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
