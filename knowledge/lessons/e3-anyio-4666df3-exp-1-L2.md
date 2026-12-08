---
id: e3-anyio-4666df3-exp-1-L2
run: e3-anyio-4666df3-exp-1
task: anyio-4666df3
skill: invariant-test-generation
skill_version: 1.0.0
kind: failure
code: test-invalid-failure
stage: test-generation
confidence: observed
source: diagnosis
recurrence: 1
created: 2026-12-08T12:05:49+00:00
status: open
---
# Generated test failed for a reason other than the invariant

A generated test failed for a reason other than the expected invariant (setup/teardown error, unpredicted exception, unrelated assertion) and was rejected (1 of 3 attempt(s))

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- attempt 1: the test fails, but not because the invariant is violated: tests/test_asr_generated.py::TestCapacityLimiterCancellation::test_cancelled_waiter_does_not_strand_next_waiter[asyncio]: the failing assertion (line 63: assert b_got_token, () names none of the expected invariants (If a queued waiter is cancelled and capacity is free, the next non-cancelled waiter must acquire a token without n

## Candidate generalisation

A test must fail only through an explicit invariant assertion (with a message naming the invariant) or an exception the bug report predicts. Setup and teardown must not be able to fail: release servers, listeners and task groups only after the code under test has finished, and never assert a precondition as if it were the invariant.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
