---
id: e4-anyio-6f122ab-exp-2-L7
run: e4-anyio-6f122ab-exp-2
task: anyio-6f122ab
skill: interruption-safety-repair-patterns
skill_version: 1.0.0
kind: reflection-skill-gap
code: reflection:repair:repair-a-lost-wake-up-by-passing-the-sig
stage: repair
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T18:23:00+00:00
status: open
stages: repair
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: skill-gap
---
# Repair a lost wake-up by passing the signal to the next waiter before re-raising

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F22] Repair attempt 1: executed; problem: none; test problem reported: none; rationale: Restored invariant: a waiter that leaves Condition.wait() by cancellation (or any other exception) must not use up a notification. Cause (from the code, consistent with the failing test on all four backends): notif...
- [F23] Agent's skill feedback (interruption-safety-repair-patterns, Patterns): No pattern covers a lost wake-up, where a waiter has been dequeued and signalled but is cancelled before it can act. Shielding cleanup or releasing in `finally` does not recover the pending notification. Instead: In the waite...
- [F27] survivor M04: judged test-gap, strategy assert-resource-released - The current test calls notify() before the cancelled W1 resumes, so W1's event is already set and the `not event.is_set()` branch never runs. If W1 finishes cancelling before notify(), the mutant leaves its stale event in the queu...
- [F30] Regression check: clean; baseline pass (231 passed) in 30.4s; repaired pass (231 passed) in 29.7s
- [F45] Hidden evaluation: agent test on upstream buggy/fixed: detects-bug; hidden reference tests pass on the agent's repair: True; agent changed the same functions as the reference fix: True; reference tests fail on the buggy and pass on the fixed version: True
- graded observed: cites facts of the run that show it

## Candidate generalisation

The catalogue has no pattern for a waiter that was dequeued and signalled but cancelled before it could act, and shielding or releasing in `finally` does not recover that signal. In the waiter's exception path, detect that it was already signalled, synchronously signal the next queued waiter with no await, and re-raise. Keep the separate cleanup for a waiter that was not yet signalled, which must still be removed from the queue. Applies when: A notification, permit or item is assigned to a specific queued waiter before that waiter runs, and an interruption can make it leave without using it.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
