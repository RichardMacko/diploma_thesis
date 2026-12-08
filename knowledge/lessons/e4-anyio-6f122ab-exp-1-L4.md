---
id: e4-anyio-6f122ab-exp-1-L4
run: e4-anyio-6f122ab-exp-1
task: anyio-6f122ab
skill: interruption-safety-repair-patterns
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:patterns
stage: repair
confidence: observed
source: agent
recurrence: 3
created: 2026-12-08T17:39:49+00:00
status: open
stages: repair
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
seen_in: [e3-anyio-4666df3-exp-2-L5, e4-anyio-6f122ab-off-1-L6]
---
# The agent had to adapt the Patterns

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (repair stage, its own report): No pattern covers a lost wake-up, where a notifier has already dequeued and signalled a waiter that then exits with cancellation. Shielding cleanup or releasing in `finally` does not recover the pending notification. Instead: In the waiter's exception handler, detected that it had already been signalled, synchronously signalled the next queued waiter without any await, then re-raised the original exception.
- hidden evaluation: what the agent built this way is valid

## Recurrence

The same finding was recorded for this skill in 2 earlier lesson(s): e3-anyio-4666df3-exp-2-L5, e4-anyio-6f122ab-off-1-L6.

## Candidate generalisation

In the waiter's exception handler, detected that it had already been signalled, synchronously signalled the next queued waiter without any await, then re-raised the original exception.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
