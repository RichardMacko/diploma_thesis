---
id: e4-anyio-6f122ab-exp-1-L6
run: e4-anyio-6f122ab-exp-1
task: anyio-6f122ab
skill: interruption-safety-repair-patterns
skill_version: 1.0.0
kind: reflection-check
code: reflection:repair:check-native-task-cancel-and-the-cleanup
stage: repair
confidence: hypothesis
source: reflection
recurrence: 1
created: 2026-12-08T17:39:49+00:00
status: open
stages: repair
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: check
---
# Check native Task.cancel() and the cleanup await outside the patched handler

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- [F4] Analysis hypotheses (unverified at that point): ["With the order cancel() then notify(1) and no await between, A's event.wait() raises the cancellation exception even though its event is set by then, on both asyncio and trio. B then stays blocked. This needs to be confirmed by running the test.",...
- [F30] Review - unverified: Native asyncio Task.cancel() is not exercised, neither during event.wait() nor during the lock reacquisition. The reproduction uses only CancelScope.cancel().
- [F31] Review - unverified: Only one ordering is tested: cancel() then notify(1) with no await between. notify() before cancel() in the same step, notify_all(), notify(n>1), several cancelled waiters, a late-arriving waiter and an empty queue after notification are not covered.
- [F38] Review - sibling path: Hypothesis, needs a test: the lock reacquisition in the `finally` block is outside the patched `except`. On asyncio, an AnyIO shielded CancelScope does not stop a native Task.cancel(). A native cancel arriving while a notified waiter is blocked in `await self.acquire()` aft...
- [F39] Review - sibling path: Same hypothesis, lock ownership: such a native cancel could leave wait() without the lock, on both the normal and the exception path. The enclosing `async with condition` would then try to release a lock the task does not own, which may mask the CancelledError with a Runtim...
- graded hypothesis: the model marks it as its interpretation

## Candidate generalisation

After fixing the interrupted-wait handler, trace every later await on the way out, such as reacquiring a lock in a finally block. On asyncio an AnyIO shield does not stop a native Task.cancel(), so test that route there: it might drop the signal or leave without the lock. This run suspected this only at review and never executed it, and it also left the signal-then-cancel order untested. Applies when: A waiter must reacquire or restore something after being woken or cancelled, and the library can run on asyncio where callers may use Task.cancel().

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
