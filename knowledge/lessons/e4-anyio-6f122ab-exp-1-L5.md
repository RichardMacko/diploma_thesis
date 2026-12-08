---
id: e4-anyio-6f122ab-exp-1-L5
run: e4-anyio-6f122ab-exp-1
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: reflection-try-first
code: reflection:strategy:lost-wake-up-cancel-one-queued-waiter-an
stage: strategy
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T17:39:49+00:00
status: open
stages: strategy
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: try-first
---
# Lost wake-up: cancel one queued waiter and signal in the same step, then forward the signal in the repair

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F13] Chosen strategy cancel-at-await-point; rationale: The fault needs a waiter that is already queued and suspended at `await event.wait()` inside Condition.wait(), then cancelled while notify(1) selects its event. wait_all_tasks_blocked() puts each waiter at that await in a known FIFO order. Calling...
- [F18] Agent's skill feedback (deterministic-interruption-injection, cancel-at-await-point (technique and template)): The template cancels the whole task group and then asserts. This bug needs only one of several blocked tasks cancelled, in the same synchronous step as the competing wake-up, while the o...
- [F19] Test generation attempt 1: accepted - fails on buggy code (assertion) in 4 test(s)
- [F21] Repair attempt 1: executed; problem: none; test problem reported: none; rationale: Restored invariant: a notification must not be consumed by a waiter whose wait() ends in an exception while another waiter is queued. Cause: notify() can pop and set the event of a waiter that is already cancelled ...
- [F22] Agent's skill feedback (interruption-safety-repair-patterns, Patterns): No pattern covers a lost wake-up, where a notifier has already dequeued and signalled a waiter that then exits with cancellation. Shielding cleanup or releasing in `finally` does not recover the pending notification. Instead:...
- [F28] Regression check: clean; baseline pass (231 passed) in 30.2s; repaired pass (231 passed) in 30.1s
- [F44] Hidden evaluation: agent test on upstream buggy/fixed: detects-bug; hidden reference tests pass on the agent's repair: True; agent changed the same functions as the reference fix: True; reference tests fail on the buggy and pass on the fixed version: True
- graded observed: cites facts of the run that show it

## Candidate generalisation

Give the target waiter its own cancel scope, queue several waiters one at a time with wait_all_tasks_blocked(), then call scope.cancel() and the wake-up with no await between them. Snapshot which tasks woke once all are blocked, cancel the task group only for cleanup, and assert afterwards so a stranded waiter cannot hang the test. For the repair, have an interrupted waiter that finds itself already signalled pass the signal synchronously to the next queued waiter and re-raise. The skill's whole-task-group cancellation template did not fit this case, and interruption-safety-repair-patterns had no pattern for this handoff. Applies when: A primitive dequeues and signals a specific waiter, and that waiter can be cancelled before it resumes, leaving other waiters blocked.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
