---
id: e3-anyio-4666df3-exp-1-L10
run: e3-anyio-4666df3-exp-1
task: anyio-4666df3
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: reflection-skill-gap
code: reflection:test-generation:for-a-lost-wake-up-cancel-one-queued-wai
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
reflection: skill-gap
---
# For a lost wake-up, cancel one queued waiter and trigger the hand-off with no await between

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F11] Chosen strategy cancel-at-await-point; rationale: The suspected defect needs a waiter that is already queued and suspended at `await event.wait()` in acquire_on_behalf_of, then cancelled and picked by release() before its exception handler runs. wait_all_tasks_blocked() puts both waiters at that ...
- [F16] Agent's skill feedback (deterministic-interruption-injection, cancel-at-await-point template): The template cancels the whole task group and then asserts. This bug needs only one of several waiters cancelled, followed by a second synchronous action, and a surviving waiter observed while it is sti...
- [F17] Agent's skill feedback (deterministic-interruption-injection, Techniques: cancel-at-await-point): It describes blocking on an Event or lock the test controls and cancelling at that point. It does not cover the window where a waiter has been cancelled but has not yet resumed and another operation ...
- [F19] Test generation attempt 2: accepted - fails on buggy code (assertion) in 3 test(s)
- [F21] First accepted test (excerpt): from __future__ import annotations import pytest from anyio import ( CancelScope, CapacityLimiter, Event, create_task_group, wait_all_tasks_blocked, ) pytestmark = pytest.mark.anyio class TestCapacityLimiterCancellation: async def test_cancelled_waiter_does_not_stra...
- [F33] Hidden evaluation: agent test on upstream buggy/fixed: detects-bug; hidden reference tests pass on the agent's repair: None; agent changed the same functions as the reference fix: None; reference tests fail on the buggy and pass on the fixed version: True
- graded observed: cites facts of the run that show it

## Candidate generalisation

The cancel-at-await-point template, which cancels the whole task group, does not fit this window. Queue two waiters on the primitive itself in a known order using wait_all_tasks_blocked(), give the first its own CancelScope, then cancel it and perform the capacity hand-off synchronously. Let the loop settle, snapshot whether the second waiter progressed, and only then clean up the group so a stranded waiter cannot hang the test. Applies when: Locks, semaphores, limiters, queues or pools where a waiter can be selected for a wake-up after it was cancelled but before it resumes.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
