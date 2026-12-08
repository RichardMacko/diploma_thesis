---
id: e4-anyio-6f122ab-off-1-L10
run: e4-anyio-6f122ab-off-1
task: anyio-6f122ab
skill: interruption-safety-repair-patterns
skill_version: 1.0.0
kind: reflection-check
code: reflection:repair:probe-the-reverse-ordering-and-native-ta
stage: repair
confidence: hypothesis
source: reflection
recurrence: 1
created: 2026-12-08T16:54:20+00:00
status: open
stages: repair
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: check
---
# Probe the reverse ordering and native Task.cancel() before treating a handoff repair as complete

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- [F4] Analysis hypotheses (unverified at that point): ["The lost wakeup occurs when the waiter's cancel scope is cancelled first and notify(1) is called immediately afterwards, before the waiter resumes. The cancelled task is still queued, its event gets set, and it then raises with event.is_set() true...
- [F32] Review - unverified: Which backends and variants ran (asyncio, uvloop, eager task factory, trio) is not stated, and neither are the Python version, platform or environment image. pytest.mark.anyio alone does not show which backends were parametrized.
- [F33] Review - unverified: The reverse ordering, notify() followed by cancel before the waiter resumes, is not tested. Hypothesis: asyncio raises CancelledError and takes the new branch, while trio may return normally from wait().
- [F34] Review - unverified: Native asyncio Task.cancel(), including during lock reacquisition, is not tested.
- [F40] Review - sibling path: Hypothesis, most relevant: on the asyncio backend, a native Task.cancel() (not an AnyIO cancel scope) is not blocked by CancelScope(shield=True). If the finally block reacquires the lock under such a shield (the test's description and usual AnyIO design suggest it does, but...
- [F41] Review - sibling path: By design, but worth documenting: if an AnyIO scope is cancelled while a notified waiter is in the shielded reacquire, wait() is expected to return normally and the cancellation to arrive at a later checkpoint. The notification then counts as consumed and is not forwarded, ...
- graded hypothesis: the model marks it as its interpretation

## Candidate generalisation

Run the wakeup-then-cancel order on each backend separately, since a waiter may return normally on one and raise on another. On asyncio, also deliver a native Task.cancel() while a signalled waiter is reacquiring the lock, because an AnyIO shield may not block it and the signal could be lost on a path the handler does not cover. Report which backends actually ran. Applies when: A waiter has a second await, such as a shielded lock reacquisition, between being signalled and returning, or the library supports several event loop backends.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
