---
id: e4-anyio-6f122ab-off-1-L9
run: e4-anyio-6f122ab-off-1
task: anyio-6f122ab
skill: invariant-test-generation
skill_version: 1.0.0
kind: reflection-try-first
code: reflection:test-generation:also-test-cancellation-before-the-wakeup
stage: test-generation
confidence: observed
source: reflection
recurrence: 1
created: 2026-12-08T16:54:20+00:00
status: open
stages: test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: try-first
---
# Also test cancellation before the wakeup and entry with an already cancelled scope

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- [F25] Mutation of the repaired code, first test version: killed 5/7; survivors: M01 drop-cancel-checkpoint, M04 drop-cleanup-call
- [F26] Improvement iteration 1: accepted; newly killed ['M01', 'M04']; reasons:
- [F27] survivor M01: judged test-gap, strategy assert-resource-released - Not equivalent. With the checkpoint, an already-cancelled wait() raises without ever releasing the lock. Without it, wait() queues an event, releases the lock, gets cancelled in event.wait() and then reacquires. A task queued on t...
- [F28] survivor M04: judged test-gap, strategy assert-resource-released - The existing test cancels A and notifies it before A resumes, so event.is_set() is true and the remove() branch never runs. If A is cancelled and allowed to leave wait() before notify(), the mutant leaves A's stale event at the he...
- [F29] Final mutation result on the repaired code: {'killed': 7, 'survived': 0, 'invalid': 0, 'error': 0, 'total': 7, 'claimed_equivalent': 0, 'score': 1.0, 'score_excluding_claimed_equivalent': 1.0}
- [F48] Mutants of the reference fix: U01 drop-cancel-checkpoint: agent test killed, reference tests survived; U02 drop-cleanup-call: agent test killed, reference tests killed; U03 narrow-base-exception: agent test killed, reference tests killed; U04 drop-cleanup-call: agent test killed, reference tests ...
- corrects an earlier belief of the run: The first accepted test covered only the reported race and left two mutants alive (F25); the improvement loop added coverage that killed them (F26, F29).
- graded observed: cites facts of the run that show it

## Candidate generalisation

Add two neighbouring tests from the start. First, let a waiter finish cancelling before the wakeup, then assert that no stale queue entry remains and that the next wakeup reaches a live waiter. Second, call the operation in an already cancelled scope and assert that a task queued on the lock did not get to run, because checking only that cancellation propagates does not detect a missing entry checkpoint. Applies when: A blocking primitive that keeps a waiter queue and releases and reacquires a lock, or has an explicit cancellation checkpoint on entry.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
