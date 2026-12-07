---
id: e2-a995cdf-off-1-L1
run: e2-a995cdf-off-1
task: anyio-a995cdf
skill: test-evaluation-mutation
skill_version: 1.0.0
kind: success
code: refinement-accepted
stage: improvement
confidence: observed
source: improvement
recurrence: 3
created: 2026-12-07T21:17:52+00:00
status: open
seen_in: [20261207T173622Z-anyio-c237c32-L2, e2-a995cdf-exp-1-L1]
---
# Survivor-driven refinement killed ['M03']

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- strategies ['assert-cancellation-propagated']
- M03 (test-gap): Without checkpoint_if_cancelled(), aclose() and context manager exit return normally although the caller's scope is cancelled, so code up to the next checkpoint still runs. This is observable, so the mutant is not equivalent. It is reachable from the reported scenario (cancellation during context manager exit). The current tests call `await checkpoint()` right after the close and set `reached` only afterwards. That explicit checkpoint delivers the pending cancellation itself and hides the missing one. The fix is to record, with no intervening await, whether control passed the close, and to assert that it did not. This is expected from cancel scope semantics but has not been run here.

## Recurrence

The same finding was recorded for this skill in 2 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L2, e2-a995cdf-exp-1-L1.

## Candidate generalisation

Keep this operator->strategy mapping.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
