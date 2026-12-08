---
id: e4-anyio-6f122ab-off-2-L10
run: e4-anyio-6f122ab-off-2
task: anyio-6f122ab
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: reflection-skill-gap
code: reflection:strategy:expired-or-pre-cancelled-scopes-suit-an-
stage: strategy
confidence: hypothesis
source: reflection
recurrence: 1
created: 2026-12-08T18:11:14+00:00
status: open
stages: strategy
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: skill-gap
---
# Expired or pre-cancelled scopes suit an entry-checkpoint guard test, not a race that needs a suspended waiter

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- [F12] Strategy candidates (rule score, experience adjustment): timeout-expiry 5, cancel-at-await-point 4, pre-cancelled-scope 4, early-close 3, exception-injection 3
- [F14] Rejected strategy timeout-expiry: It is ranked first, but an already-expired deadline acts before the operation starts. checkpoint_if_cancelled() in wait() raises before the waiter is enqueued or the lock released, so no notification can be handed to it and the race is never reached.
- [F18] Agent's skill feedback (deterministic-interruption-injection, timeout-expiry strategy and the catalogue ranking): It was ranked highest for an interruption timed 'during' the operation, but an already-expired deadline behaves like pre-cancellation. An entry checkpoint raises before the operation ...
- [F26] Mutation of the repaired code, first test version: killed 6/7; survivors: M01 drop-cancel-checkpoint
- [F27] Improvement iteration 1: accepted; newly killed ['M01']; reasons:
- [F28] survivor M01: judged test-gap, strategy assert-cancellation-propagated - Not equivalent. With checkpoint_if_cancelled(), wait() called in an already cancelled scope raises before it releases the lock. Without it, wait() queues an event and releases the lock, is cancelled at event.wait(), then has...
- [F37] Review - unverified: Per-test outcomes on the buggy code were not given. test_wait_when_already_cancelled_does_not_release_lock exercises behaviour this patch does not touch, so it probably passes on both versions and should not count as detecting the bug.
- corrects an earlier belief of the run: The initial test did not cover the entry checkpoint; the mutation loop exposed this and a further test closed the gap (F26-F28). The rejection of timeout expiry for the race itself was reasoned, not executed.
- graded hypothesis: the model marks it as its interpretation

## Candidate generalisation

Do not take the catalogue's top rank for timeout expiry at face value: if the operation checks for cancellation on entry, an already-expired deadline never reaches the suspended state. Add a separate pre-cancelled test showing that no resource is released, for example with a competing task queued for it, because asserting only that cancellation propagates may not detect a removed checkpoint. Do not count that guard test as reproducing the race. Applies when: The interruption must land during a suspended operation that also has a cancellation checkpoint before it registers or releases anything.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
