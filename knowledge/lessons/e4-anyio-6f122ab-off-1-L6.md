---
id: e4-anyio-6f122ab-off-1-L6
run: e4-anyio-6f122ab-off-1
task: anyio-6f122ab
skill: interruption-safety-repair-patterns
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:patterns
stage: repair
confidence: observed
source: agent
recurrence: 2
created: 2026-12-08T16:54:20+00:00
status: open
stages: repair
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
seen_in: [e3-anyio-4666df3-exp-2-L5]
---
# The agent had to adapt the Patterns

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (repair stage, its own report): No pattern covers a one-shot wakeup or grant that has already been handed to a waiter which is then cancelled before it can use it. Shielding, releasing in `finally` and re-raising do not by themselves restore it. Instead: In the interruption handler, checked whether the waiter had already been signalled. If so, handed the signal to the next queued waiter before re-raising; if not, only dequeued itself. The handoff was done synchronously on the queue because the public notify call requires a lock that is not held at that point.
- hidden evaluation: what the agent built this way is valid

## Recurrence

The same finding was recorded for this skill in 1 earlier lesson(s): e3-anyio-4666df3-exp-2-L5.

## Candidate generalisation

In the interruption handler, checked whether the waiter had already been signalled. If so, handed the signal to the next queued waiter before re-raising; if not, only dequeued itself. The handoff was done synchronously on the queue because the public notify call requires a lock that is not held at that point.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
