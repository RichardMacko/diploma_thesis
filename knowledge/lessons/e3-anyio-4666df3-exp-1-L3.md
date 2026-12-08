---
id: e3-anyio-4666df3-exp-1-L3
run: e3-anyio-4666df3-exp-1
task: anyio-4666df3
skill: invariant-test-generation
skill_version: 1.0.0
kind: failure
code: mutant-survived:drop-cancel-checkpoint
stage: test-generation
confidence: hypothesis
source: evaluation
recurrence: 1
created: 2026-12-08T12:05:49+00:00
status: open
---
# Generated test misses `drop-cancel-checkpoint` mutant (reference tests miss it too)

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- U01 drop-cancel-checkpoint in CapacityLimiter.acquire_on_behalf_of: removed `await AsyncIOBackend.checkpoint_if_cancelled()`
- reference tests: survived
- U04 drop-cancel-checkpoint in CapacityLimiter.acquire_on_behalf_of: removed `await AsyncIOBackend.cancel_shielded_checkpoint()`

## Candidate generalisation

A surviving `drop-cancel-checkpoint` mutant may concern behaviour outside the reported bug. Check whether the property it probes belongs to the bug before adding an assertion for it.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
