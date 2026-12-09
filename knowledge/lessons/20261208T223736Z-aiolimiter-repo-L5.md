---
id: 20261208T223736Z-aiolimiter-repo-L5
run: 20261208T223736Z-aiolimiter-repo
task: repo:aiolimiter
skill: repository-interruption-test-suite
skill_version: 1.1.0
kind: battery-pattern
code: battery:mutation-check-of-a-passing-hand-off-tes
stage: exploration
confidence: hypothesis
source: repository-run
recurrence: 1
created: 2026-12-08T22:43:27+00:00
status: open
stages: exploration
battery: new
---
# Mutation check of a passing hand-off test

New battery pattern.

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- In this run the existing cancellation test still passed against such a mutant while the new P1 test failed, showing the check separates tests that reach the window from those that do not.

## Candidate generalisation

When hand-off / lost-wake-up tests pass, verify that they open the window: lay a mutant over the code that removes the pass-on step (the re-wake on a cancelled or completed waiter) and run the tests on the throw-away copy.
- fits: any waiter queue whose tests all pass
- techniques: cancelled-after-signal
- invariants: no-hang

### Test skeleton

```python
# not a test: a procedure
# 1. copy the production file to the overlay, delete the pass-on call
# 2. run the hand-off tests with the overlay -> expect failure
# 3. clear the overlay
```

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
