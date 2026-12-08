---
id: e3-anyio-4666df3-exp-1-L11
run: e3-anyio-4666df3-exp-1
task: anyio-4666df3
skill: invariant-test-generation
skill_version: 1.0.0
kind: reflection-check
code: reflection:test-generation:one-cancel-then-hand-off-interleaving-le
stage: test-generation
confidence: hypothesis
source: reflection
recurrence: 1
created: 2026-12-08T12:05:49+00:00
status: open
stages: test-generation
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: check
---
# One cancel-then-hand-off interleaving leaves much of the cancellation behaviour untested

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- [F4] Analysis hypotheses (unverified at that point): ['Main reproduction: scope_a.cancel() immediately followed by release() makes release() pop A (whose cancellation handler has not run yet) and set an event nobody will consume, leaving B blocked on asyncio while the test passes on trio.', 'The rever...
- [F21] First accepted test (excerpt): from __future__ import annotations import pytest from anyio import ( CancelScope, CapacityLimiter, Event, create_task_group, wait_all_tasks_blocked, ) pytestmark = pytest.mark.anyio class TestCapacityLimiterCancellation: async def test_cancelled_waiter_does_not_stra...
- [F32] Agent-side outcome: test reproduces bug True, repair validated False, mutation score None; stop reason: no repair made the generated test pass
- [F34] Mutants of the reference fix: U01 drop-cancel-checkpoint: agent test survived, reference tests survived; U02 narrow-base-exception: agent test killed, reference tests killed; U03 swallow-cancellation: agent test killed, reference tests survived; U04 drop-cancel-checkpoint: agent test survived, re...
- graded hypothesis: the model marks it as its interpretation

## Candidate generalisation

After the main reproduction, consider separate tests for neighbouring paths: hand-off before cancel, native task.cancel(), other operations that wake waiters, and cancellation at other await points of the same operation. Here the agent's test killed only 3 of 8 hidden mutants and no mutation score was produced during the run. Whether these variants would kill the survivors was not tested, and the reference tests also missed them. Applies when: A single reproducing test has been accepted for a wait or acquire operation that has several cancellation points or wake-up triggers, especially if no mutation loop will run.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
