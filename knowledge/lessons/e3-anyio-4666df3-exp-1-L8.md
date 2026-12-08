---
id: e3-anyio-4666df3-exp-1-L8
run: e3-anyio-4666df3-exp-1
task: anyio-4666df3
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:template:cancel-at-await-point
stage: strategy
confidence: observed
source: agent
recurrence: 2
created: 2026-12-08T12:05:49+00:00
status: open
stages: strategy, test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
seen_in: [20261207T173622Z-anyio-c237c32-L4]
---
# The agent had to adapt the template of strategy `cancel-at-await-point`

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, its own report): The template cancels the whole task group and then asserts. This bug needs only one of several waiters cancelled, followed by a second synchronous action, and a surviving waiter observed while it is still running. Cancelling the group would remove the evidence. Instead: Give the victim its own cancel scope, call cancel and the triggering action with no await between them, let the loop settle, snapshot the state, and only then cancel the group and assert.
- hidden evaluation: what the agent built this way is valid

## Recurrence

The same finding was recorded for this skill in 1 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L4.

## Candidate generalisation

Give the victim its own cancel scope, call cancel and the triggering action with no await between them, let the loop settle, snapshot the state, and only then cancel the group and assert.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
