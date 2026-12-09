---
id: 20261208T223736Z-aiolimiter-repo-L3
run: 20261208T223736Z-aiolimiter-repo
task: repo:aiolimiter
skill: repository-interruption-test-suite
skill_version: 1.1.0
kind: repository-avoid
code: repository:test-generation:do-not-use-wait-for-coro-0-for-zero-dead
stage: test-generation
confidence: hypothesis
source: repository-run
recurrence: 1
created: 2026-12-08T22:43:27+00:00
status: open
stages: test-generation
project: aiolimiter
---
# Do not use wait_for(coro, 0) for zero-deadline tests

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- asyncio.wait_for source, 3.12

## Candidate generalisation

On Python 3.12+ asyncio.wait_for with timeout <= 0 cancels a not-yet-started task regardless of the code; use asyncio.timeout(0) / timeout_at(past) so asyncio semantics are not reported as a library defect.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
