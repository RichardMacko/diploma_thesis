---
id: e4-anyio-6f122ab-exp-2-L3
run: e4-anyio-6f122ab-exp-2
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: strategy
code: strategy-outcome:cancel-at-await-point:valid-reproduction
stage: strategy
confidence: confirmed
source: evaluation
recurrence: 8
created: 2026-12-08T18:23:00+00:00
status: open
strategy: cancel-at-await-point
result: valid-reproduction
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
seen_in: [20261207T173622Z-anyio-c237c32-L3, e3-anyio-4666df3-exp-1-L7, e3-anyio-4666df3-exp-2-L2, e4-anyio-6f122ab-exp-1-L2, e4-anyio-6f122ab-off-1-L3, e4-anyio-6f122ab-off-2-L3, f4-anyio-d517ee1-1-L4]
---
# Strategy `cancel-at-await-point` produced a test that the hidden evaluation confirmed as valid

## Confidence: confirmed

Established by independent evidence (hidden evaluation of this run).

## Evidence

- hidden evaluation of the agent's test: detects-bug
- bug: trigger cancellation, timing during, frameworks anyio, asyncio, trio

## Recurrence

The same finding was recorded for this skill in 7 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L3, e3-anyio-4666df3-exp-1-L7, e3-anyio-4666df3-exp-2-L2, e4-anyio-6f122ab-exp-1-L2, e4-anyio-6f122ab-off-1-L3, e4-anyio-6f122ab-off-2-L3, f4-anyio-d517ee1-1-L4.

## Candidate generalisation

For a cancellation bug (during), strategy `cancel-at-await-point` produced a test that the hidden evaluation confirmed as valid.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
