---
id: e4-anyio-6f122ab-off-2-L4
run: e4-anyio-6f122ab-off-2
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:timeout-expiry-strategy-and-the-catalogue-rankin
stage: strategy
confidence: observed
source: agent
recurrence: 1
created: 2026-12-08T18:11:14+00:00
status: open
stages: strategy, test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
---
# The agent had to adapt the timeout-expiry strategy and the catalogue ranking

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, its own report): It was ranked highest for an interruption timed 'during' the operation, but an already-expired deadline behaves like pre-cancellation. An entry checkpoint raises before the operation reaches the state where the race exists. Instead: Rejected it. It should be listed as matching only the 'before' timing, unless the deadline can be made to expire under test control while the operation is suspended.
- hidden evaluation: what the agent built this way is valid

## Candidate generalisation

Rejected it. It should be listed as matching only the 'before' timing, unless the deadline can be made to expire under test control while the operation is suspended.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
