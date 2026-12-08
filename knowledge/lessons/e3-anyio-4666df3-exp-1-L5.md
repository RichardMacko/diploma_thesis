---
id: e3-anyio-4666df3-exp-1-L5
run: e3-anyio-4666df3-exp-1
task: anyio-4666df3
skill: invariant-test-generation
skill_version: 1.0.0
kind: failure
code: mutant-survived:drop-cleanup-call
stage: test-generation
confidence: hypothesis
source: evaluation
recurrence: 2
created: 2026-12-08T12:05:49+00:00
status: open
seen_in: [f4-anyio-d517ee1-1-L1]
---
# Generated test misses `drop-cleanup-call` mutant (reference tests miss it too)

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- U06 drop-cleanup-call in CapacityLimiter.acquire_on_behalf_of: removed cleanup call `self.release()`
- reference tests: survived

## Recurrence

The same finding was recorded for this skill in 1 earlier lesson(s): f4-anyio-d517ee1-1-L1.

## Candidate generalisation

A surviving `drop-cleanup-call` mutant may concern behaviour outside the reported bug. Check whether the property it probes belongs to the bug before adding an assertion for it.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
