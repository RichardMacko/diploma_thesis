---
id: e2-a995cdf-exp-1-L1
run: e2-a995cdf-exp-1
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
seen_in: [20261207T173622Z-anyio-c237c32-L2, e2-a995cdf-off-1-L1]
---
# Survivor-driven refinement killed ['M03']

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- strategies ['assert-cancellation-propagated']
- M03 (test-gap): Every test calls `await checkpoint()` right after the context exit or `aclose()`. That call delivers the pending cancellation itself, so `cancelled_caught` is True and the 'code after ran' flag stays False even without `checkpoint_if_cancelled()` in `aclose()`. The mutant is not equivalent: without that line, `aclose()` returns normally in a cancelled scope and the caller's following synchronous code runs until the next checkpoint. The scenario is the one in the bug report (cancellation around close or context exit). Fix: remove the extra checkpoint so that `aclose()` or `__aexit__` is the only possible delivery point.

## Recurrence

The same finding was recorded for this skill in 2 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L2, e2-a995cdf-off-1-L1.

## Candidate generalisation

Keep this operator->strategy mapping.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
