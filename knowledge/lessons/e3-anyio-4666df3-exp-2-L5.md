---
id: e3-anyio-4666df3-exp-2-L5
run: e3-anyio-4666df3-exp-2
task: anyio-4666df3
skill: interruption-safety-repair-patterns
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:patterns
stage: repair
confidence: observed
source: agent
recurrence: 1
created: 2026-12-08T16:13:20+00:00
status: open
stages: repair
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
---
# The agent had to adapt the Patterns

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (repair stage, its own report): No pattern covers a lost wake-up, where a waiter is selected by a notifier (removed from the queue and signalled) and then cancelled before it resumes. The resource is a pending notification rather than something already acquired, so shielding or releasing in `finally` does not apply directly. Instead: In the waiter's exception handler, detected that it had already been signalled and, if capacity was still free, forwarded the notification synchronously to the next queued waiter before re-raising.
- hidden evaluation: what the agent built this way is valid

## Candidate generalisation

In the waiter's exception handler, detected that it had already been signalled and, if capacity was still free, forwarded the notification synchronously to the next queued waiter before re-raising.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
