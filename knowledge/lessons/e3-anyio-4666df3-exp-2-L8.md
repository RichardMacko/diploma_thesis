---
id: e3-anyio-4666df3-exp-2-L8
run: e3-anyio-4666df3-exp-2
task: anyio-4666df3
skill: test-evaluation-mutation
skill_version: 1.0.0
kind: reflection-check
code: reflection:improvement:a-full-mutation-score-did-not-show-that-
stage: improvement
confidence: hypothesis
source: reflection
recurrence: 1
created: 2026-12-08T16:13:20+00:00
status: open
stages: improvement
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: check
---
# A full mutation score did not show that the new handoff guard or the other cancellation orderings were tested

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- [F31] Final mutation result on the repaired code: {'killed': 8, 'survived': 0, 'invalid': 0, 'error': 0, 'total': 8, 'claimed_equivalent': 0, 'score': 1.0, 'score_excluding_claimed_equivalent': 1.0}
- [F34] Review - unverified: Native Task.cancel() issued after the wake-up (release() first, then cancel) on a queued waiter. The test only does scope.cancel() before the wake-up.
- [F35] Review - unverified: Several waiters cancelled in the same step, where the handoff has to chain or skip already-cancelled entries.
- [F36] Review - unverified: The false branches of the new guard: an empty queue after the selected waiter is cancelled, and no free capacity (a newcomer took the token, or total_tokens was lowered). The test always has a second waiter and free capacity.
- [F37] Review - unverified: The 8/8 mutation score does not show the guard is fully tested. The mutants are not listed, and by reading the test, removing `len(self._borrowers) < self._total_tokens` or `self._wait_queue` from the condition would not be detected.
- corrects an earlier belief of the run: The 1.0 mutation score (F31) was qualified by the review: it does not show the guard is fully tested (F37).
- graded hypothesis: the model marks it as its interpretation

## Candidate generalisation

After adding a conditional handoff, remove each condition by hand and confirm that some test fails. Add cases for an empty queue, no free capacity at forwarding time, several waiters cancelled in one step, and notify followed by native Task.cancel(). In this run the review judged by reading that dropping either guard condition would go undetected despite 8/8 mutants killed; this was not executed. Applies when: A repair adds a branch inside a cancellation handler and test strength is judged mainly by a mutation score.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
