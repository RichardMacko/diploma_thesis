---
id: e3-anyio-4666df3-exp-1-L12
run: e3-anyio-4666df3-exp-1
task: anyio-4666df3
skill: invariant-test-generation
skill_version: 1.0.0
kind: reflection-avoid
code: reflection:test-generation:state-the-violated-invariant-in-the-mess
stage: test-generation
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T12:05:49+00:00
status: open
stages: test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: avoid
---
# State the violated invariant in the message of the assertion that fails first

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F18] Test generation attempt 1: rejected - the test fails, but not because the invariant is violated: tests/test_asr_generated.py::TestCapacityLimiterCancellation::test_cancelled_waiter_does_not_strand_next_waiter[asyncio]: the failing assertion (line 63: assert b_got_token, () names none of the expec...
- [F19] Test generation attempt 2: accepted - fails on buggy code (assertion) in 3 test(s)
- [F21] First accepted test (excerpt): from __future__ import annotations import pytest from anyio import ( CancelScope, CapacityLimiter, Event, create_task_group, wait_all_tasks_blocked, ) pytestmark = pytest.mark.anyio class TestCapacityLimiterCancellation: async def test_cancelled_waiter_does_not_stra...
- [F29] Diagnosis finding test-invalid-failure (observed, warning): A generated test failed for a reason other than the expected invariant (setup/teardown error, unpredicted exception, unrelated assertion) and was rejected (1 of 3 attempt(s))
- graded observed: cites facts of the run that show it

## Candidate generalisation

A first test was rejected because its failing assertion, a bare progress flag check, named none of the expected invariants. Order the assertions so that the first one to fail on buggy code checks an expected invariant, and put that invariant's wording and the observed state in its message. Applies when: The pipeline accepts a failing test only if the failure can be matched to a declared invariant.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
