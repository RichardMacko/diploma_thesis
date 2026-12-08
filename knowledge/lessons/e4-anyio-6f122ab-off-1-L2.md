---
id: e4-anyio-6f122ab-off-1-L2
run: e4-anyio-6f122ab-off-1
task: anyio-6f122ab
skill: test-evaluation-mutation
skill_version: 1.0.0
kind: success
code: refinement-accepted
stage: improvement
confidence: observed
source: improvement
recurrence: 9
created: 2026-12-08T16:54:20+00:00
status: open
seen_in: [20261207T173622Z-anyio-c237c32-L2, ablation-anyio-noskills-1-L1, demo-anyio-2-L1, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, e3-anyio-4666df3-exp-2-L1, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1]
---
# Survivor-driven refinement killed ['M01', 'M04']

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- strategies ['assert-resource-released']
- M01 (test-gap): Not equivalent. With the checkpoint, an already-cancelled wait() raises without ever releasing the lock. Without it, wait() queues an event, releases the lock, gets cancelled in event.wait() and then reacquires. A task queued on the lock can therefore run inside what the caller treats as an uninterrupted critical section. The cancellation still propagates through event.wait(), so the suggested 'assert-cancellation-propagated' strategy alone would not kill this mutant. The test must observe that the lock was not handed over. This concerns the cancellation behaviour of Condition.wait(), which the report asks to investigate, but it is not the lost-notification bug itself. The new test is a regression guard and is not expected to detect the original bug (hypothesis: the buggy revision was not shown).
- M04 (test-gap): The existing test cancels A and notifies it before A resumes, so event.is_set() is true and the remove() branch never runs. If A is cancelled and allowed to leave wait() before notify(), the mutant leaves A's stale event at the head of the queue. tasks_waiting then stays too high, and a later notify(1) is consumed by the dead entry while B stays blocked. This is directly related to the reported symptom.

## Recurrence

The same finding was recorded for this skill in 8 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L2, ablation-anyio-noskills-1-L1, demo-anyio-2-L1, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, e3-anyio-4666df3-exp-2-L1, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1.

## Candidate generalisation

Keep this operator->strategy mapping.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
