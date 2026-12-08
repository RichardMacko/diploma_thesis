---
id: e4-anyio-6f122ab-off-2-L9
run: e4-anyio-6f122ab-off-2
task: anyio-6f122ab
skill: interruption-safety-repair-patterns
skill_version: 1.0.0
kind: reflection-check
code: reflection:repair:check-the-other-interruption-windows-of-
stage: repair
confidence: hypothesis
source: reflection
recurrence: 1
created: 2026-12-08T18:11:14+00:00
status: open
stages: repair
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: check
---
# Check the other interruption windows of a hand-off, not only the one the first test triggers

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- [F4] Analysis hypotheses (unverified at that point): ['With the order cancel() then notify(1) and no await between them, the cancelled waiter raises from event.wait() while event.is_set() is True on both asyncio and trio, so the second waiter stays blocked. This depends on backend and Event internals ...
- [F33] Review - unverified: Native asyncio Task.cancel(), both while blocked in event.wait() and during the lock re-acquisition.
- [F34] Review - unverified: The reverse ordering, notify(1) followed by cancel. The test only covers cancel followed by notify with no await in between.
- [F35] Review - unverified: notify_all(), notify(n>1), several notified waiters cancelled together, a forwarded recipient that is itself cancelled, no remaining waiter, and a late waiter joining before the hand-off.
- [F41] Review - sibling path: Hypothesis, most important to check: the lock re-acquisition in the `finally` block is outside the new `except` clause. On asyncio, an AnyIO shielded CancelScope does not necessarily block a native Task.cancel(). If that interrupts the re-acquire after a successful event.wa...
- [F42] Review - sibling path: Hypothesis: an AnyIO scope cancelled after notify() has already set the event, but before the waiter resumes, may let wait() return normally on asyncio and deliver the cancellation at a later checkpoint. The notification is then consumed by a task that may not finish acting...
- graded hypothesis: the model marks it as its interpretation

## Candidate generalisation

Before settling a repair, list each point where the woken task can still be interrupted, including cleanup that awaits after a successful wake-up, such as re-acquiring a resource. Test native asyncio Task.cancel() separately from scope cancellation, since a shielded CancelScope may not stop it. Also try wake-then-cancel, multiple wake-ups and a forwarded recipient that is itself cancelled. Applies when: A repair forwards or returns a wake-up from an exception handler around the main await, while further awaits follow it.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
