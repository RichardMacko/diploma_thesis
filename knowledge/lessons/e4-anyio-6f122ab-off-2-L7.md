---
id: e4-anyio-6f122ab-off-2-L7
run: e4-anyio-6f122ab-off-2
task: anyio-6f122ab
skill: interruption-safety-repair-patterns
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:patterns
stage: repair
confidence: observed
source: agent
recurrence: 4
created: 2026-12-08T18:11:14+00:00
status: open
stages: repair
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
seen_in: [e3-anyio-4666df3-exp-2-L5, e4-anyio-6f122ab-exp-1-L4, e4-anyio-6f122ab-off-1-L6]
---
# The agent had to adapt the Patterns

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (repair stage, its own report): No pattern covers a one-shot wake-up, permit or ownership that has already been handed to a waiter which is then interrupted before consuming it. Shielding, releasing in `finally` and re-raising do not by themselves return or forward the hand-off. Instead: In the interruption handler, detected that the hand-off had already happened and forwarded it synchronously to the next queued waiter, then re-raised. A suggested catalogue entry is 'forward or return a consumed notification on interruption', with a note that the public notify/release method may be unusable there if it requires a lock that has not been re-acquired yet.
- hidden evaluation: what the agent built this way is valid

## Recurrence

The same finding was recorded for this skill in 3 earlier lesson(s): e3-anyio-4666df3-exp-2-L5, e4-anyio-6f122ab-exp-1-L4, e4-anyio-6f122ab-off-1-L6.

## Candidate generalisation

In the interruption handler, detected that the hand-off had already happened and forwarded it synchronously to the next queued waiter, then re-raised. A suggested catalogue entry is 'forward or return a consumed notification on interruption', with a note that the public notify/release method may be unusable there if it requires a lock that has not been re-acquired yet.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
