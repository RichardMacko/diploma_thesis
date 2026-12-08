---
id: e4-anyio-6f122ab-exp-2-L6
run: e4-anyio-6f122ab-exp-2
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: reflection-try-first
code: reflection:test-generation:lost-wake-up-cancel-only-the-victim-s-sc
stage: test-generation
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T18:23:00+00:00
status: open
stages: test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: try-first
---
# Lost wake-up: cancel only the victim's scope, then signal in the same synchronous step

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F13] Chosen strategy cancel-at-await-point; rationale: The suspected window needs a waiter that is already queued and suspended at `await event.wait()` and then receives both a cancellation and a notification before it resumes. `wait_all_tasks_blocked()` places both waiters at that await in a known FI...
- [F18] Agent's skill feedback (deterministic-interruption-injection, cancel-at-await-point technique and template): The template cancels the whole task group and assumes cancellation is the only action. A lost-wakeup race needs one particular task cancelled while another stays live, plus a competing wak...
- [F19] Test generation attempt 1: rejected - the test fails, but not because the invariant is violated: tests/test_asr_generated.py::TestConditionCancellation::test_notify_not_lost_when_first_waiter_cancelled[asyncio]: the failing assertion (line 54: assert w2_woken, () names none of the expected invari...
- [F20] Test generation attempt 2: accepted - fails on buggy code (assertion) in 4 test(s)
- [F21] First accepted test (excerpt): from __future__ import annotations from anyio import ( CancelScope, Condition, create_task_group, wait_all_tasks_blocked, ) NOTIFICATION_INVARIANT = ( "If notify(1) is called while at least two tasks are waiting, at least one waiter " "that is not cancelled must ret...
- [F42] Diagnosis finding test-invalid-failure (observed, warning): A generated test failed for a reason other than the expected invariant (setup/teardown error, unpredicted exception, unrelated assertion) and was rejected (1 of 2 attempt(s))
- [F45] Hidden evaluation: agent test on upstream buggy/fixed: detects-bug; hidden reference tests pass on the agent's repair: True; agent changed the same functions as the reference fix: True; reference tests fail on the buggy and pass on the fixed version: True
- graded observed: cites facts of the run that show it

## Candidate generalisation

Give the victim its own CancelScope, queue the waiters one at a time with wait_all_tasks_blocked(), then cancel the victim and send the wake-up with no await between them. Record whether the other waiter progressed before cancelling the task group as cleanup, because that cleanup can hide a stranded waiter. The skill's template, which cancels the whole task group and has no competing wake-up, did not fit this case. Put the declared invariant text in the message of the assertion expected to fail, since an earlier attempt here was rejected when its failing assertion named no expected invariant. Applies when: A queued waiter can be signalled and cancelled before it resumes, in locks, conditions, semaphores, queues or similar hand-off primitives tested through AnyIO scope cancellation.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
