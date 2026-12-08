---
id: e3-anyio-4666df3-exp-2-L4
run: e3-anyio-4666df3-exp-2
task: anyio-4666df3
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:rules
stage: strategy
confidence: observed
source: agent
recurrence: 1
created: 2026-12-08T16:13:20+00:00
status: open
stages: strategy, test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
---
# The agent had to adapt the Rules

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, its own report): There is no guidance for bugs whose symptom is a hang. Asserting inside the task group, or waiting for the stranded task, can block the failing test. Instead: Wait until all tasks are blocked, snapshot the state, cancel the task group, and assert after it exits.
- hidden evaluation: what the agent built this way is valid

## Candidate generalisation

Wait until all tasks are blocked, snapshot the state, cancel the task group, and assert after it exits.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
