---
id: e4-anyio-6f122ab-off-2-L6
run: e4-anyio-6f122ab-off-2
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:techniques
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
# The agent had to adapt the Techniques

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, its own report): No technique covers a race between cancellation and a competing wake-up (notify, set, release) aimed at the same suspended task, where the order of the two calls decides whether the bug appears. Instead: Block the victim at the await, then call cancel and the wake-up back to back in one synchronous step with no await between them. Confirm on each backend that this order reaches the intended path.
- hidden evaluation: what the agent built this way is valid

## Candidate generalisation

Block the victim at the await, then call cancel and the wake-up back to back in one synchronous step with no await between them. Confirm on each backend that this order reaches the intended path.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
