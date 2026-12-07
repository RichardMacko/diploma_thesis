---
id: demo-anyio-1-L1
run: demo-anyio-1
task: anyio-tempdir-cleanup-cancel
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: strategy
code: strategy-outcome:pre-cancelled-scope:valid-reproduction
stage: strategy
confidence: confirmed
source: evaluation
recurrence: 4
created: 2026-12-07T21:17:53+00:00
status: open
strategy: pre-cancelled-scope
result: valid-reproduction
trigger: cancellation
timing: before
frameworks: [anyio, asyncio, trio]
seen_in: [demo-anyio-2-L2, e2-a995cdf-exp-1-L2, e2-a995cdf-off-1-L2]
---
# Strategy `pre-cancelled-scope` produced a test that the hidden evaluation confirmed as valid

## Confidence: confirmed

Established by independent evidence (hidden evaluation of this run).

## Evidence

- hidden evaluation of the agent's test: detects-bug
- bug: trigger cancellation, timing before, frameworks anyio, asyncio, trio

## Recurrence

The same finding was recorded for this skill in 3 earlier lesson(s): demo-anyio-2-L2, e2-a995cdf-exp-1-L2, e2-a995cdf-off-1-L2.

## Candidate generalisation

For a cancellation bug (before), strategy `pre-cancelled-scope` produced a test that the hidden evaluation confirmed as valid.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
