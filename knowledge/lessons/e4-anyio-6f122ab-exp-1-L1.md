---
id: e4-anyio-6f122ab-exp-1-L1
run: e4-anyio-6f122ab-exp-1
task: anyio-6f122ab
skill: test-evaluation-mutation
skill_version: 1.0.0
kind: success
code: refinement-accepted
stage: improvement
confidence: observed
source: improvement
recurrence: 10
created: 2026-12-08T17:39:49+00:00
status: open
seen_in: [20261207T173622Z-anyio-c237c32-L2, ablation-anyio-noskills-1-L1, demo-anyio-2-L1, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, e3-anyio-4666df3-exp-2-L1, e4-anyio-6f122ab-off-1-L2, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1]
---
# Survivor-driven refinement killed ['M01']

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- strategies ['assert-cancellation-propagated']
- M01 (test-gap): Not equivalent. In the repaired code, wait() called in an already cancelled scope raises before it releases the lock. In the mutant it queues an event, calls release(), is cancelled inside event.wait() and then reacquires under a shield, so a task already queued on the lock can take it in between. The caller still sees the cancellation in both versions, so the suggested pytest.raises assertion alone would not kill the mutant. The test must also assert that the lock was never handed over. The current test only cancels a waiter that is already blocked, so it never reaches this path. The scenario is a different one from the notify() race, but it is part of the cancellation behaviour of Condition.wait() that the report asks to investigate. That the new test kills M01 on both asyncio and trio is expected from reading the code, not verified by running it.

## Recurrence

The same finding was recorded for this skill in 9 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L2, ablation-anyio-noskills-1-L1, demo-anyio-2-L1, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, e3-anyio-4666df3-exp-2-L1, e4-anyio-6f122ab-off-1-L2, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1.

## Candidate generalisation

Keep this operator->strategy mapping.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
