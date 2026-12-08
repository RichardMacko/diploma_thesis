---
id: e4-anyio-6f122ab-exp-2-L8
run: e4-anyio-6f122ab-exp-2
task: anyio-6f122ab
skill: invariant-test-generation
skill_version: 1.0.0
kind: reflection-try-first
code: reflection:improvement:also-test-cancellation-completed-before-
stage: improvement
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T18:23:00+00:00
status: open
stages: improvement
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: try-first
---
# Also test cancellation completed before the signal, and cancellation already pending on entry

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F24] Mutation of the repaired code, first test version: killed 5/7; survivors: M01 drop-cancel-checkpoint, M04 drop-cleanup-call
- [F25] Improvement iteration 1: accepted; newly killed ['M01', 'M04']; reasons:
- [F26] survivor M01: judged test-gap, strategy assert-cancellation-propagated - Not equivalent. With the checkpoint, an already-cancelled wait() raises before touching the lock or the waiter queue. Without it, wait() enqueues an event, releases the lock, is cancelled at event.wait() and then reacquires ...
- [F27] survivor M04: judged test-gap, strategy assert-resource-released - The current test calls notify() before the cancelled W1 resumes, so W1's event is already set and the `not event.is_set()` branch never runs. If W1 finishes cancelling before notify(), the mutant leaves its stale event in the queu...
- [F28] Final mutation result on the repaired code: {'killed': 7, 'survived': 0, 'invalid': 0, 'error': 0, 'total': 7, 'claimed_equivalent': 0, 'score': 1.0, 'score_excluding_claimed_equivalent': 1.0}
- [F46] Mutants of the reference fix: U01 drop-cancel-checkpoint: agent test killed, reference tests survived; U02 drop-cleanup-call: agent test killed, reference tests killed; U03 narrow-base-exception: agent test killed, reference tests killed; U04 drop-cleanup-call: agent test killed, reference tests ...
- corrects an earlier belief of the run: The review said the added tests appear to exercise behaviour the patch does not change and are not evidence for the fix (F37). That limit stands for the fix itself, but the mutation results show the added scenarios increased detection of regressions in the surrounding cancellation handling (F24, F25, F28).
- graded observed: cites facts of the run that show it

## Candidate generalisation

A signal-then-resume race test does not reach the cleanup for an unsignalled waiter, so add a scenario where the victim finishes cancelling first and a later signal must still reach a live waiter. For an operation entered with cancellation already pending, asserting that the cancellation propagates may not detect a missing entry checkpoint. Also assert that no side effect happened, for example that a task queued on the lock did not get to run in between. Applies when: The operation has an entry cancellation check and separate cleanup for signalled and unsignalled waiters, and the first test covers only the main race.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
