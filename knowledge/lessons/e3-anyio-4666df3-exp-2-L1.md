---
id: e3-anyio-4666df3-exp-2-L1
run: e3-anyio-4666df3-exp-2
task: anyio-4666df3
skill: test-evaluation-mutation
skill_version: 1.0.0
kind: success
code: refinement-accepted
stage: improvement
confidence: observed
source: improvement
recurrence: 8
created: 2026-12-08T16:13:20+00:00
status: open
seen_in: [20261207T173622Z-anyio-c237c32-L2, ablation-anyio-noskills-1-L1, demo-anyio-2-L1, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1]
---
# Survivor-driven refinement killed ['M01', 'M04', 'M05', 'M06', 'M07']

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- strategies ['assert-cancellation-propagated', 'assert-resource-released', 'interrupt-with-cancellation']
- M01 (test-gap): Not equivalent. With an already cancelled scope and free capacity, the mutant takes the token, and the following shielded checkpoint hides the scope cancellation, so acquire() returns normally. The original raises before borrowing. The link to the bug report is weaker than for the waiter path, but a cancelled caller that keeps a token can leave later waiters blocked.
- M04 (test-gap): Not equivalent. Without the checkpoint, the uncontended acquire() no longer yields, so a pending native Task.cancel() is not delivered inside acquire(). The call returns and the caller holds a token while a queued task stays blocked.
- M05 (test-gap): The anyio shield does not block native Task.cancel(), so CancelledError (a BaseException) can arrive at the shielded checkpoint. 'except Exception' skips release(), which leaks the token and strands queued waiters. The current test never interrupts the uncontended path.
- M06 (test-gap): Same path as M05. Without release(), a natively cancelled acquirer leaks its token and the queued waiter is never woken.
- M07 (test-gap): Same path as M05. Swallowing the CancelledError makes acquire() return normally after the token was already released, so the caller wrongly believes it holds a token.

## Recurrence

The same finding was recorded for this skill in 7 earlier lesson(s): 20261207T173622Z-anyio-c237c32-L2, ablation-anyio-noskills-1-L1, demo-anyio-2-L1, e2-a995cdf-exp-1-L1, e2-a995cdf-off-1-L1, f4-anyio-d517ee1-1-L3, f6-anyio-f6a15f6-713c98-1-L1.

## Candidate generalisation

Keep this operator->strategy mapping.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
