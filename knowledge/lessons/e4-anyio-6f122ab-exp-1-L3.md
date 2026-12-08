---
id: e4-anyio-6f122ab-exp-1-L3
run: e4-anyio-6f122ab-exp-1
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:template:cancel-at-await-point
stage: strategy
confidence: observed
source: agent
recurrence: 5
created: 2026-12-08T17:39:49+00:00
status: open
stages: strategy, test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
seen_in: [20261207T173622Z-anyio-c237c32-L4, e3-anyio-4666df3-exp-1-L8, e3-anyio-4666df3-exp-2-L3, e4-anyio-6f122ab-off-1-L4]
---
# The agent had to adapt the template of strategy `cancel-at-await-point`

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, its own report): The template cancels the whole task group and then asserts. This bug needs only one of several blocked tasks cancelled, in the same synchronous step as the competing wake-up, while the others stay alive to be observed. Instead: Give the target task its own cancel scope, queue the tasks one at a time to fix their order, and call cancel and then the wake-up with no await between them. Snapshot the state once all tasks are blocked, and cancel the task group only to clean up.
- hidden evaluation: what the agent built this way is valid

## Recurrence

The same finding was recorded for this skill in 4 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L4, e3-anyio-4666df3-exp-1-L8, e3-anyio-4666df3-exp-2-L3, e4-anyio-6f122ab-off-1-L4.

## Candidate generalisation

Give the target task its own cancel scope, queue the tasks one at a time to fix their order, and call cancel and then the wake-up with no await between them. Snapshot the state once all tasks are blocked, and cancel the task group only to clean up.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
