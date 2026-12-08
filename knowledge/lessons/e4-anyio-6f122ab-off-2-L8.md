---
id: e4-anyio-6f122ab-off-2-L8
run: e4-anyio-6f122ab-off-2
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: reflection-try-first
code: reflection:strategy:for-cancel-versus-wake-up-races-cancel-t
stage: strategy
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T18:11:14+00:00
status: open
stages: strategy
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: try-first
---
# For cancel-versus-wake-up races, cancel the blocked victim and send the wake-up in one synchronous step, then forward the lost hand-off

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F13] Chosen strategy cancel-at-await-point; rationale: The reported race needs a waiter that is already registered in the queue and suspended at `await event.wait()` inside Condition.wait(). It is then cancelled and notified before it resumes. wait_all_tasks_blocked() puts the waiters at that await wi...
- [F19] Agent's skill feedback (deterministic-interruption-injection, cancel-at-await-point template): The template cancels the whole task group, which also cancels the other waiters whose progress is the thing to observe. Instead: Give only the victim task its own cancel scope and cancel that. Cancel th...
- [F20] Agent's skill feedback (deterministic-interruption-injection, Techniques): No technique covers a race between cancellation and a competing wake-up (notify, set, release) aimed at the same suspended task, where the order of the two calls decides whether the bug appears. Instead: Block the victim a...
- [F22] Test generation attempt 2: accepted - fails on buggy code (assertion) in 4 test(s)
- [F24] Repair attempt 1: executed; problem: none; test problem reported: none; rationale: Restores the invariant that a cancelled waiter must not use up a notification. An already-set event in the `except BaseException` handler of Condition.wait() means notify() popped this waiter and handed it a wake-u...
- [F31] Regression check: clean; baseline pass (231 passed) in 31.7s; repaired pass (231 passed) in 31.3s
- [F47] Hidden evaluation: agent test on upstream buggy/fixed: detects-bug; hidden reference tests pass on the agent's repair: True; agent changed the same functions as the reference fix: True; reference tests fail on the buggy and pass on the fixed version: True
- corrects an earlier belief of the run: The cancel-then-wake ordering was only a hypothesis in F3 and F13; the later test run and hidden evaluation (F22, F47) showed that the test detects the bug. The record does not establish which backends reproduced it (F32).
- graded observed: cites facts of the run that show it

## Candidate generalisation

Give only the victim its own CancelScope, use wait_all_tasks_blocked() to queue the victim and at least two other waiters in a known order, then cancel the victim and issue the wake-up with no await between them. Assert that exactly one other waiter proceeds, that the victim still sees cancellation, and that the end state is clean. For the repair, detect in the interruption path that the wake-up was already handed over, forward it synchronously to the next waiter, and re-raise. Applies when: A one-shot wake-up, permit or ownership is handed to a queued waiter that can be cancelled before consuming it.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
