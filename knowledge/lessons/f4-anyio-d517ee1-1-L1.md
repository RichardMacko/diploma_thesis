---
id: f4-anyio-d517ee1-1-L1
run: f4-anyio-d517ee1-1
task: anyio-d517ee1
skill: invariant-test-generation
skill_version: 1.0.0
kind: failure
code: mutant-survived:drop-cleanup-call
stage: test-generation
confidence: hypothesis
source: evaluation
recurrence: 1
created: 2026-12-07T21:17:52+00:00
status: open
---
# Generated test misses `drop-cleanup-call` mutant (reference tests miss it too)

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- U05 drop-cleanup-call in Lock.acquire: removed cleanup call `self._waiters.remove(item)`
- reference tests: survived
- U12 drop-cleanup-call in Semaphore.acquire: removed cleanup call `self._waiters.remove(fut)`

## Candidate generalisation

A surviving `drop-cleanup-call` mutant may concern behaviour outside the reported bug. Check whether the property it probes belongs to the bug before adding an assertion for it.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
