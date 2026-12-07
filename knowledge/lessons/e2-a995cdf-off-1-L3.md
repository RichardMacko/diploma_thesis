---
id: e2-a995cdf-off-1-L3
run: e2-a995cdf-off-1
task: anyio-a995cdf
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:template:pre-cancelled-scope
stage: strategy
confidence: observed
source: agent
recurrence: 1
created: 2026-12-07T21:17:52+00:00
status: open
stages: strategy, test-generation
trigger: cancellation
timing: during-cleanup
frameworks: [anyio, asyncio, trio]
---
# The agent had to adapt the template of strategy `pre-cancelled-scope`

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, strategy rationale): The template also needs one change: omit the inner `pytest.raises`, which would catch the cancellation before the scope does and leave `scope.cancelled_caught` False.
- hidden evaluation: what the agent built this way is valid

## Candidate generalisation

When using strategy `pre-cancelled-scope`: The template also needs one change: omit the inner `pytest.raises`, which would catch the cancellation before the scope does and leave `scope.cancelled_caught` False.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
