---
id: e2-a995cdf-off-1-L2
run: e2-a995cdf-off-1
task: anyio-a995cdf
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: strategy
code: strategy-outcome:pre-cancelled-scope:valid-reproduction
stage: strategy
confidence: confirmed
source: evaluation
recurrence: 1
created: 2026-12-07T21:17:52+00:00
status: open
strategy: pre-cancelled-scope
result: valid-reproduction
trigger: cancellation
timing: during-cleanup
frameworks: [anyio, asyncio, trio]
---
# Strategy `pre-cancelled-scope` produced a test that the hidden evaluation confirmed as valid

## Confidence: confirmed

Established by independent evidence (hidden evaluation of this run).

## Evidence

- hidden evaluation of the agent's test: detects-bug
- bug: trigger cancellation, timing during-cleanup, frameworks anyio, asyncio, trio

## Candidate generalisation

For a cancellation bug (during-cleanup), strategy `pre-cancelled-scope` produced a test that the hidden evaluation confirmed as valid.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
