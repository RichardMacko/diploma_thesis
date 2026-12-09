---
id: 20261208T223736Z-aiolimiter-repo-L2
run: 20261208T223736Z-aiolimiter-repo
task: repo:aiolimiter
skill: repository-interruption-test-suite
skill_version: 1.1.0
kind: repository-check
code: repository:test-generation:validate-a-passing-hand-off-test-with-a-
stage: test-generation
confidence: hypothesis
source: repository-run
recurrence: 1
created: 2026-12-08T22:43:27+00:00
status: open
stages: test-generation
project: aiolimiter
---
# Validate a passing hand-off test with a mutant

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- mutant without done-callback re-wake: only the new P1 test failed

## Candidate generalisation

If no finding appears, overlay a mutant that removes the pass-on step and confirm the hand-off test fails; otherwise the test may never reach the window.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
