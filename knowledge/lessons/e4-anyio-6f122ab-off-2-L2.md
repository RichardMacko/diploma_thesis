---
id: e4-anyio-6f122ab-off-2-L2
run: e4-anyio-6f122ab-off-2
task: anyio-6f122ab
skill: test-evaluation-mutation
skill_version: 1.0.0
kind: success
code: refinement-accepted
stage: improvement
confidence: observed
source: improvement
recurrence: 11
created: 2026-12-08T18:11:14+00:00
status: open
seen_in: [20261207T173622Z-anyio-c237c32-L2, ablation-anyio-noskills-1-L1, demo-anyio-2-L1, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, e3-anyio-4666df3-exp-2-L1, e4-anyio-6f122ab-exp-1-L1, e4-anyio-6f122ab-off-1-L2, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1]
---
# Survivor-driven refinement killed ['M01']

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- strategies ['assert-cancellation-propagated']
- M01 (test-gap): Not equivalent. With checkpoint_if_cancelled(), wait() called in an already cancelled scope raises before it releases the lock. Without it, wait() queues an event and releases the lock, is cancelled at event.wait(), then has to re-acquire under a shield. A task already queued on the lock can therefore take it and run inside the caller's critical section. The existing test only cancels a waiter that is already blocked in wait(), so it never reaches this path. The suggested assertion (cancellation propagates) would not kill M01 by itself, because the mutant still raises the cancellation at event.wait(). The new test must also assert that the lock was never handed to another task. This is part of the cancellation behaviour of Condition.wait() that the report asks to investigate. The new test guards against this regression and is not claimed to reproduce the reported bug; the existing test still does that. These conclusions come from reading the code, as nothing was run.

## Recurrence

The same finding was recorded for this skill in 10 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L2, ablation-anyio-noskills-1-L1, demo-anyio-2-L1, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, e3-anyio-4666df3-exp-2-L1, e4-anyio-6f122ab-exp-1-L1, e4-anyio-6f122ab-off-1-L2, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1.

## Candidate generalisation

Keep this operator->strategy mapping.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
