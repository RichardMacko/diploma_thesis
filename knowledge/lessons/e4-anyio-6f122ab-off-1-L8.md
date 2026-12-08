---
id: e4-anyio-6f122ab-off-1-L8
run: e4-anyio-6f122ab-off-1
task: anyio-6f122ab
skill: interruption-safety-repair-patterns
skill_version: 1.0.0
kind: reflection-skill-gap
code: reflection:repair:a-one-shot-wakeup-given-to-a-cancelled-w
stage: repair
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T16:54:20+00:00
status: open
stages: repair
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: skill-gap
---
# A one-shot wakeup given to a cancelled waiter must be passed on before re-raising

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F23] Repair attempt 1: executed; problem: none; test problem reported: none; rationale: Restores the invariant that a notification consumed by a cancelled waiter is passed to a still-waiting task. notify() pops the waiter's event and sets it, so when wait() exits with an exception and its event is alr...
- [F24] Agent's skill feedback (interruption-safety-repair-patterns, Patterns): No pattern covers a one-shot wakeup or grant that has already been handed to a waiter which is then cancelled before it can use it. Shielding, releasing in `finally` and re-raising do not by themselves restore it. Instead: In...
- [F31] Regression check: clean; baseline pass (231 passed) in 30.4s; repaired pass (231 passed) in 29.8s
- [F46] Agent-side outcome: test reproduces bug True, repair validated True, mutation score 1.0; stop reason: none
- [F47] Hidden evaluation: agent test on upstream buggy/fixed: detects-bug; hidden reference tests pass on the agent's repair: True; agent changed the same functions as the reference fix: True; reference tests fail on the buggy and pass on the fixed version: True
- graded observed: cites facts of the run that show it

## Candidate generalisation

The skill's patterns (shield, release in finally, re-raise) do not by themselves restore a grant that was already handed to a waiter. In the interruption handler, check whether this waiter was already signalled: if so, hand the signal to the next queued waiter, otherwise only dequeue itself, and re-raise in both cases. If the public wakeup call requires a lock that is not held at that point, do the handoff synchronously on the internal queue. Applies when: A primitive removes a waiter from its queue when signalling it, so a later cancellation of that waiter would lose the signal.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
