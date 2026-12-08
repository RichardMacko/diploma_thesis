---
id: e4-anyio-6f122ab-exp-1-L7
run: e4-anyio-6f122ab-exp-1
task: anyio-6f122ab
skill: invariant-test-generation
skill_version: 1.0.0
kind: reflection-try-first
code: reflection:improvement:add-a-separate-already-cancelled-on-entr
stage: improvement
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T17:39:49+00:00
status: open
stages: improvement
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: try-first
---
# Add a separate already-cancelled-on-entry test that asserts the lock never changed hands

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F23] Mutation of the repaired code, first test version: killed 6/7; survivors: M01 drop-cancel-checkpoint
- [F24] Improvement iteration 1: accepted; newly killed ['M01']; reasons:
- [F25] survivor M01: judged test-gap, strategy assert-cancellation-propagated - Not equivalent. In the repaired code, wait() called in an already cancelled scope raises before it releases the lock. In the mutant it queues an event, calls release(), is cancelled inside event.wait() and then reacquires un...
- [F26] Final mutation result on the repaired code: {'killed': 7, 'survived': 0, 'invalid': 0, 'error': 0, 'total': 7, 'claimed_equivalent': 0, 'score': 1.0, 'score_excluding_claimed_equivalent': 1.0}
- [F33] Review - unverified: The second test (wait() in an already cancelled scope) does not exercise the added branch, since it ends with no notification and no queued waiter. It guards lock ownership and is not evidence for this fix. The evidence is reported per file, so it does not show whether this t...
- [F45] Mutants of the reference fix: U01 drop-cancel-checkpoint: agent test killed, reference tests survived; U02 drop-cleanup-call: agent test killed, reference tests killed; U03 narrow-base-exception: agent test killed, reference tests killed; U04 drop-cleanup-call: agent test killed, reference tests ...
- corrects an earlier belief of the run: Pre-cancellation was rejected as a way to reproduce the bug (F14). That does not make it useless: the mutation loop later showed an already-cancelled case was needed to cover the entry checkpoint (F23-F25).
- graded observed: cites facts of the run that show it

## Candidate generalisation

A test that cancels an already blocked waiter does not constrain the cancellation checkpoint at the start of the operation. Add a case that calls it in an already cancelled scope while another task is queued for the lock, and assert that the lock was never handed over. Asserting only that cancellation propagates is not enough, because it can still propagate after the checkpoint is removed. Treat this as a guard on the operation's contract, not as evidence for the lost-wake-up fix. Applies when: An async operation checks for cancellation before releasing or transferring a resource, and mutation testing or review needs that ordering protected.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
