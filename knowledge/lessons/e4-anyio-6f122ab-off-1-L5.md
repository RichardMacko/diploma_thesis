---
id: e4-anyio-6f122ab-off-1-L5
run: e4-anyio-6f122ab-off-1
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:timeout-expiry-strategy-catalogue-timing-match-a
stage: strategy
confidence: observed
source: agent
recurrence: 1
created: 2026-12-08T16:54:20+00:00
status: open
stages: strategy, test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
---
# The agent had to adapt the timeout-expiry strategy (catalogue timing match and ranking)

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, its own report): It was ranked first as matching timing 'during', but an already-expired deadline is equivalent to pre-cancellation. It is observed at the first checkpoint and cannot interrupt a later await. Instead: Treat expired-deadline injection as 'before' timing only, and use controlled cancellation at the await point for 'during' timing.
- hidden evaluation: what the agent built this way is valid

## Candidate generalisation

Treat expired-deadline injection as 'before' timing only, and use controlled cancellation at the await point for 'during' timing.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
