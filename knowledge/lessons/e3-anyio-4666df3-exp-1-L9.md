---
id: e3-anyio-4666df3-exp-1-L9
run: e3-anyio-4666df3-exp-1
task: anyio-4666df3
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:techniques-cancel-at-await-point
stage: strategy
confidence: observed
source: agent
recurrence: 1
created: 2026-12-08T12:05:49+00:00
status: open
stages: strategy, test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
---
# The agent had to adapt the Techniques: cancel-at-await-point

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, its own report): It describes blocking on an Event or lock the test controls and cancelling at that point. It does not cover the window where a waiter has been cancelled but has not yet resumed and another operation hands it a wake-up. Instead: Block the waiters on the primitive under test itself, and order the cancel and the hand-off synchronously in the test task.
- hidden evaluation: what the agent built this way is valid

## Candidate generalisation

Block the waiters on the primitive under test itself, and order the cancel and the hand-off synchronously in the test task.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
