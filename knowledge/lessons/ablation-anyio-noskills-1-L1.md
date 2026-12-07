---
id: ablation-anyio-noskills-1-L1
run: ablation-anyio-noskills-1
task: anyio-tempdir-cleanup-cancel
skill: test-evaluation-mutation
skill_version: 1.0.0
kind: success
code: refinement-accepted
stage: improvement
confidence: observed
source: improvement
recurrence: 6
created: 2026-12-07T21:17:52+00:00
status: open
seen_in: [20261207T173622Z-anyio-c237c32-L2, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1]
---
# Survivor-driven refinement killed ['M05']

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- strategies ['assert-cancellation-propagated']
- M05 (test-gap): Without `checkpoint_if_cancelled()`, cleanup() still removes the directory but returns normally, so the pending cancellation is not delivered at that point. The existing test misses this because it only checks cancellation through the later unshielded `await checkpoint()`. That checkpoint raises in an already-cancelled scope whether or not cleanup() re-raised, so `survived_post_checkpoint` stays False and `cancelled_caught` stays True under the mutant. The test also explicitly accepts `reached_after_cleanup` being True. The mutant is reachable from the bug scenario (cleanup() called in an already-cancelled scope) and is not equivalent, because cleanup() raising or not raising is observable. The fix is to assert that cleanup() itself raises the cancellation exception, using pytest.raises inside the cancelled scope, and then check that the directory is gone.

## Recurrence

The same finding was recorded for this skill in 5 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L2, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1.

## Candidate generalisation

Keep this operator->strategy mapping.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
