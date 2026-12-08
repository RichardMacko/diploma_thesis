---
id: e3-anyio-4666df3-exp-2-L9
run: e3-anyio-4666df3-exp-2
task: anyio-4666df3
skill: invariant-test-generation
skill_version: 1.0.0
kind: reflection-try-first
code: reflection:test-generation:also-interrupt-the-path-that-acquires-wi
stage: test-generation
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T16:13:20+00:00
status: open
stages: test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: try-first
---
# Also interrupt the path that acquires without waiting

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F24] Mutation of the repaired code, first test version: killed 3/8; survivors: M01 drop-cancel-checkpoint, M04 drop-cancel-checkpoint, M05 narrow-base-exception, M06 drop-cleanup-call, M07 swallow-cancellation
- [F25] Improvement iteration 1: accepted; newly killed ['M01', 'M04', 'M05', 'M06', 'M07']; reasons:
- [F26] survivor M01: judged test-gap, strategy assert-cancellation-propagated - Not equivalent. With an already cancelled scope and free capacity, the mutant takes the token, and the following shielded checkpoint hides the scope cancellation, so acquire() returns normally. The original raises before bor...
- [F27] survivor M04: judged test-gap, strategy assert-cancellation-propagated - Not equivalent. Without the checkpoint, the uncontended acquire() no longer yields, so a pending native Task.cancel() is not delivered inside acquire(). The call returns and the caller holds a token while a queued task stays...
- [F28] survivor M05: judged test-gap, strategy interrupt-with-cancellation - The anyio shield does not block native Task.cancel(), so CancelledError (a BaseException) can arrive at the shielded checkpoint. 'except Exception' skips release(), which leaks the token and strands queued waiters. The current ...
- [F29] survivor M06: judged test-gap, strategy assert-resource-released - Same path as M05. Without release(), a natively cancelled acquirer leaks its token and the queued waiter is never woken.
- [F30] survivor M07: judged test-gap, strategy assert-cancellation-propagated - Same path as M05. Swallowing the CancelledError makes acquire() return normally after the token was already released, so the caller wrongly believes it holds a token.
- [F31] Final mutation result on the repaired code: {'killed': 8, 'survived': 0, 'invalid': 0, 'error': 0, 'total': 8, 'claimed_equivalent': 0, 'score': 1.0, 'score_excluding_claimed_equivalent': 1.0}
- [F38] Review - unverified: The two acquire tests (already-cancelled scope, native cancel during uncontended acquire) exercise paths the patch does not change. They are presumably not evidence for this fix, and per-test baseline outcomes are not reported, so the failure on buggy code cannot be attribute...
- corrects an earlier belief of the run: Pre-cancelled scope was rejected at strategy time because it cannot reach the handoff window (F14). It was still needed later to cover the no-wait path (F26, F38).
- graded observed: cites facts of the run that show it

## Candidate generalisation

Alongside the queued-waiter test, call the uncontended acquire in an already-cancelled scope, and separately deliver a native Task.cancel() while it yields. An anyio shield does not stop native cancellation, so check that the cancellation propagates, no token is kept and queued tasks proceed. Report these tests separately from the bug reproduction: if the repair leaves this path unchanged, they are not evidence for the fix. Applies when: An acquire-like operation has an immediate-success branch that still yields to the event loop and undoes the acquisition if interrupted.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
