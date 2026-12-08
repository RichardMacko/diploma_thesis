---
id: e4-anyio-6f122ab-exp-2-L4
run: e4-anyio-6f122ab-exp-2
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:template:cancel-at-await-point
stage: strategy
confidence: observed
source: agent
recurrence: 7
created: 2026-12-08T18:23:00+00:00
status: open
stages: strategy, test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
seen_in: [20261207T173622Z-anyio-c237c32-L4, e3-anyio-4666df3-exp-1-L8, e3-anyio-4666df3-exp-2-L3, e4-anyio-6f122ab-exp-1-L3, e4-anyio-6f122ab-off-1-L4, e4-anyio-6f122ab-off-2-L5]
---
# The agent had to adapt the template of strategy `cancel-at-await-point`

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, its own report): The template cancels the whole task group and assumes cancellation is the only action. A lost-wakeup race needs one particular task cancelled while another stays live, plus a competing wake-up in the same scheduling step. The operation's own internal await also serves as the block point, so no test-controlled blocker or release step is needed. Instead: Give the victim task its own cancel scope and queue the tasks one at a time. Cancel that scope and then trigger the wake-up synchronously with no await between them. Snapshot state once all tasks are blocked, cancel the task group only as cleanup, and assert after it exits.
- hidden evaluation: what the agent built this way is valid

## Recurrence

The same finding was recorded for this skill in 6 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L4, e3-anyio-4666df3-exp-1-L8, e3-anyio-4666df3-exp-2-L3, e4-anyio-6f122ab-exp-1-L3, e4-anyio-6f122ab-off-1-L4, e4-anyio-6f122ab-off-2-L5.

## Candidate generalisation

Give the victim task its own cancel scope and queue the tasks one at a time. Cancel that scope and then trigger the wake-up synchronously with no await between them. Snapshot state once all tasks are blocked, cancel the task group only as cleanup, and assert after it exits.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
