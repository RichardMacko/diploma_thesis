---
id: e3-anyio-4666df3-exp-2-L6
run: e3-anyio-4666df3-exp-2
task: anyio-4666df3
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: reflection-try-first
code: reflection:test-generation:lost-wake-up-cancel-one-queued-waiter-an
stage: test-generation
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T16:13:20+00:00
status: open
stages: test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: try-first
---
# Lost wake-up: cancel one queued waiter and fire the notifier in the same event loop step, with a live waiter behind it

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F13] Chosen strategy cancel-at-await-point; rationale: The suspected fault needs a waiter that is already queued and suspended at `await event.wait()`, then cancelled before it resumes to run its exception handler, while capacity is handed to it. This strategy can set up that state. A one-token limite...
- [F18] Agent's skill feedback (deterministic-interruption-injection, cancel-at-await-point template): The template cancels the whole task group after the operation blocks. A lost wake-up needs only one of several waiters cancelled, plus the wake-up fired in the same event loop step; cancelling the group...
- [F19] Agent's skill feedback (deterministic-interruption-injection, Rules): There is no guidance for bugs whose symptom is a hang. Asserting inside the task group, or waiting for the stranded task, can block the failing test. Instead: Wait until all tasks are blocked, snapshot the state, cancel the tas...
- [F20] Test generation attempt 1: accepted - fails on buggy code (assertion) in 6 test(s)
- [F50] Hidden evaluation: agent test on upstream buggy/fixed: detects-bug; hidden reference tests pass on the agent's repair: True; agent changed the same functions as the reference fix: False; reference tests fail on the buggy and pass on the fixed version: True
- graded observed: cites facts of the run that show it

## Candidate generalisation

Give the victim its own CancelScope, queue it and then a second waiter (wait_all_tasks_blocked() after each), then call scope.cancel() and the synchronous notifier with no await between them. Do this for every notifier, such as a release and a capacity increase. Do not cancel the whole task group as the trigger, because that removes the waiter that shows the bug. Since the symptom is a hang, snapshot state once all tasks are blocked, then cancel the group and assert after it exits. Applies when: A primitive hands a resource or notification to a queued waiter by signalling it, and that waiter may be cancelled before it resumes.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
