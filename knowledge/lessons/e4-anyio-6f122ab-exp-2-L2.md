---
id: e4-anyio-6f122ab-exp-2-L2
run: e4-anyio-6f122ab-exp-2
task: anyio-6f122ab
skill: test-evaluation-mutation
skill_version: 1.0.0
kind: success
code: refinement-accepted
stage: improvement
confidence: observed
source: improvement
recurrence: 12
created: 2026-12-08T18:23:00+00:00
status: open
seen_in: [20261207T173622Z-anyio-c237c32-L2, ablation-anyio-noskills-1-L1, demo-anyio-2-L1, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, e3-anyio-4666df3-exp-2-L1, e4-anyio-6f122ab-exp-1-L1, e4-anyio-6f122ab-off-1-L2, e4-anyio-6f122ab-off-2-L2, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1]
---
# Survivor-driven refinement killed ['M01', 'M04']

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- strategies ['assert-cancellation-propagated', 'assert-resource-released']
- M01 (test-gap): Not equivalent. With the checkpoint, an already-cancelled wait() raises before touching the lock or the waiter queue. Without it, wait() enqueues an event, releases the lock, is cancelled at event.wait() and then reacquires the lock, so a task queued on the lock can run in between. The caller sees the cancellation in both versions, so the suggested propagation assertion cannot kill the mutant by itself. The test must also assert that a queued contender did not get the lock during the cancelled wait(). This concerns the cancellation behaviour of Condition.wait(), which the report asks to investigate, although it is not the lost-notification symptom itself. The kill is predicted from the code and has not been run.
- M04 (test-gap): The current test calls notify() before the cancelled W1 resumes, so W1's event is already set and the `not event.is_set()` branch never runs. If W1 finishes cancelling before notify(), the mutant leaves its stale event in the queue. A later notify(1) is then spent on that event and W2 stays blocked. A new scenario can observe this through statistics().tasks_waiting and W2 waking. The kill is predicted from the code and has not been run.

## Recurrence

The same finding was recorded for this skill in 11 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L2, ablation-anyio-noskills-1-L1, demo-anyio-2-L1, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, e3-anyio-4666df3-exp-2-L1, e4-anyio-6f122ab-exp-1-L1, e4-anyio-6f122ab-off-1-L2, e4-anyio-6f122ab-off-2-L2, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1.

## Candidate generalisation

Keep this operator->strategy mapping.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
