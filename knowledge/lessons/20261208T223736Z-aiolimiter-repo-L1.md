---
id: 20261208T223736Z-aiolimiter-repo-L1
run: 20261208T223736Z-aiolimiter-repo
task: repo:aiolimiter
skill: repository-interruption-test-suite
skill_version: 1.1.0
kind: repository-try-first
code: repository:test-generation:mock-the-loop-clock-for-time-driven-wait
stage: test-generation
confidence: hypothesis
source: repository-run
recurrence: 1
created: 2026-12-08T22:43:27+00:00
status: open
stages: test-generation
project: aiolimiter
---
# Mock the loop clock for time-driven waiter queues

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- tests/test_interruption_limiter.py (all tests deterministic, 3/3 stable)

## Candidate generalisation

For rate limiters / token buckets, patch the running loop's time() and advance it synchronously before a non-suspending trigger; timers then fire deterministically without real sleeps.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
