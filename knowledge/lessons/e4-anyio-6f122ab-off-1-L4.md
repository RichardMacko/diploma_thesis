---
id: e4-anyio-6f122ab-off-1-L4
run: e4-anyio-6f122ab-off-1
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:template:cancel-at-await-point
stage: strategy
confidence: observed
source: agent
recurrence: 4
created: 2026-12-08T16:54:20+00:00
status: open
stages: strategy, test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
seen_in: [20261207T173622Z-anyio-c237c32-L4, e3-anyio-4666df3-exp-1-L8, e3-anyio-4666df3-exp-2-L3]
---
# The agent had to adapt the template of strategy `cancel-at-await-point`

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, its own report): The template cancels the whole task group and then releases the blocked operation. A race between cancellation and a wake-up needs only one of several waiters cancelled, with the wake-up issued before that waiter resumes. Instead: Give the target task its own cancel scope, then cancel it and trigger the wake-up back to back with no await between them. Capture the state of the other waiters before cancelling the task group.
- hidden evaluation: what the agent built this way is valid

## Recurrence

The same finding was recorded for this skill in 3 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L4, e3-anyio-4666df3-exp-1-L8, e3-anyio-4666df3-exp-2-L3.

## Candidate generalisation

Give the target task its own cancel scope, then cancel it and trigger the wake-up back to back with no await between them. Capture the state of the other waiters before cancelling the task group.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
