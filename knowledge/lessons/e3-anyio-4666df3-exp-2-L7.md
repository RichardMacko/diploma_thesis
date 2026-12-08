---
id: e3-anyio-4666df3-exp-2-L7
run: e3-anyio-4666df3-exp-2
task: anyio-4666df3
skill: interruption-safety-repair-patterns
skill_version: 1.0.0
kind: reflection-skill-gap
code: reflection:repair:a-signalled-waiter-that-gets-cancelled-s
stage: repair
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T16:13:20+00:00
status: open
stages: repair
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: skill-gap
---
# A signalled waiter that gets cancelled should pass the notification on

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F22] Repair attempt 1: executed; problem: none; test problem reported: none; rationale: Restores the invariant that a free token with a live waiter is eventually acquired, with no further release() or total_tokens change. release_on_behalf_of() and the total_tokens setter hand over capacity by popping...
- [F23] Agent's skill feedback (interruption-safety-repair-patterns, Patterns): No pattern covers a lost wake-up, where a waiter is selected by a notifier (removed from the queue and signalled) and then cancelled before it resumes. The resource is a pending notification rather than something already acqu...
- [F33] Regression check: clean; baseline pass (215 passed) in 30.9s; repaired pass (215 passed) in 32.8s
- [F50] Hidden evaluation: agent test on upstream buggy/fixed: detects-bug; hidden reference tests pass on the agent's repair: True; agent changed the same functions as the reference fix: False; reference tests fail on the buggy and pass on the fixed version: True
- graded observed: cites facts of the run that show it

## Candidate generalisation

The skill has no lost wake-up pattern, and shielding or releasing in `finally` does not apply directly to a pending notification. In the waiter's cancellation handler, detect that it was already signalled. If capacity is still free and someone is queued, synchronously signal the next waiter, then re-raise. Cover every notifier that can select a waiter. Applies when: Locks, semaphores, limiters, pools or conditions where the notifier dequeues and signals a waiter but the resource is taken only after the waiter resumes.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
