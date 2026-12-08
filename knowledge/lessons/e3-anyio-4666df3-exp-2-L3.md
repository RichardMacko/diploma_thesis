---
id: e3-anyio-4666df3-exp-2-L3
run: e3-anyio-4666df3-exp-2
task: anyio-4666df3
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:template:cancel-at-await-point
stage: strategy
confidence: observed
source: agent
recurrence: 3
created: 2026-12-08T16:13:20+00:00
status: open
stages: strategy, test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
seen_in: [20261207T173622Z-anyio-c237c32-L4, e3-anyio-4666df3-exp-1-L8]
---
# The agent had to adapt the template of strategy `cancel-at-await-point`

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, its own report): The template cancels the whole task group after the operation blocks. A lost wake-up needs only one of several waiters cancelled, plus the wake-up fired in the same event loop step; cancelling the group would remove the waiter that shows the bug. Instead: Give the victim waiter its own cancel scope, queue a second live waiter behind it, and call cancel() and then the synchronous notifier with no await in between.
- hidden evaluation: what the agent built this way is valid

## Recurrence

The same finding was recorded for this skill in 2 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L4, e3-anyio-4666df3-exp-1-L8.

## Candidate generalisation

Give the victim waiter its own cancel scope, queue a second live waiter behind it, and call cancel() and then the synchronous notifier with no await in between.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
