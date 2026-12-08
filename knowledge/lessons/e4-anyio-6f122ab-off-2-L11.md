---
id: e4-anyio-6f122ab-off-2-L11
run: e4-anyio-6f122ab-off-2
task: anyio-6f122ab
skill: invariant-test-generation
skill_version: 1.0.0
kind: reflection-efficiency
code: reflection:test-generation:put-the-stated-invariant-s-text-in-the-m
stage: test-generation
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T18:11:14+00:00
status: open
stages: test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: efficiency
---
# Put the stated invariant's text in the message of the assertion that is meant to fail

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F21] Test generation attempt 1: rejected - the test fails, but not because the invariant is violated: tests/test_asr_generated.py::TestConditionCancelledNotify::test_notification_is_forwarded_when_notified_waiter_is_cancelled[asyncio]: the failing assertion (line 73: assert len(woken_after_notify) >= ...
- [F22] Test generation attempt 2: accepted - fails on buggy code (assertion) in 4 test(s)
- [F23] First accepted test (excerpt): from __future__ import annotations from anyio import ( CancelScope, Condition, create_task_group, get_cancelled_exc_class, wait_all_tasks_blocked, ) FORWARD = ( "If notify(1) selects a waiter whose wait() then raises a cancellation " "exception, and another task is ...
- [F44] Diagnosis finding test-invalid-failure (observed, warning): A generated test failed for a reason other than the expected invariant (setup/teardown error, unpredicted exception, unrelated assertion) and was rejected (1 of 2 attempt(s))
- graded observed: cites facts of the run that show it

## Candidate generalisation

Define each expected invariant as a string before writing the test, and use that exact text as the message of the matching assertion. A failure whose message names none of the expected invariants can be rejected even when the asserted condition looks relevant, which costs a generation attempt. Applies when: The tooling accepts a reproducing test only if its failure can be matched to a declared invariant.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
