---
id: e4-anyio-6f122ab-off-1-L1
run: e4-anyio-6f122ab-off-1
task: anyio-6f122ab
skill: invariant-test-generation
skill_version: 1.0.0
kind: failure
code: test-invalid-failure
stage: test-generation
confidence: observed
source: diagnosis
recurrence: 2
created: 2026-12-08T16:54:20+00:00
status: open
seen_in: [e3-anyio-4666df3-exp-1-L2]
---
# Generated test failed for a reason other than the invariant

A generated test failed for a reason other than the expected invariant (setup/teardown error, unpredicted exception, unrelated assertion) and was rejected (1 of 2 attempt(s))

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- attempt 1: the test fails, but not because the invariant is violated: tests/test_asr_generated.py::TestConditionCancelledWaiterNotification::test_notify_forwarded_when_selected_waiter_is_cancelled[asyncio]: the failing assertion (line 91: assert b_woke_after_notify, () names none of the expected invariants (If notify(1) selects a waiter that then leaves wait() with a cancellation exception, and an

## Recurrence

The same finding was recorded for this skill in 1 earlier lesson(s): e3-anyio-4666df3-exp-1-L2.

## Candidate generalisation

A test must fail only through an explicit invariant assertion (with a message naming the invariant) or an exception the bug report predicts. Setup and teardown must not be able to fail: release servers, listeners and task groups only after the code under test has finished, and never assert a precondition as if it were the invariant.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
