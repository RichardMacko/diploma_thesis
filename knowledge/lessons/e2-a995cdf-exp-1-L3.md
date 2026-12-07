---
id: e2-a995cdf-exp-1-L3
run: e2-a995cdf-exp-1
task: anyio-a995cdf
skill: deterministic-interruption-injection
skill_version: 1.0.0
kind: skill-feedback
code: skill-feedback:template:pre-cancelled-scope
stage: strategy
confidence: observed
source: agent
recurrence: 2
created: 2026-12-07T21:17:52+00:00
status: open
stages: strategy, test-generation
trigger: cancellation
timing: during-cleanup
frameworks: [anyio, asyncio, trio]
seen_in: [e2-a995cdf-off-1-L3]
---
# The agent had to adapt the template of strategy `pre-cancelled-scope`

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- agent (strategy stage, strategy rationale): The scope must be cancelled after send() rather than before the whole block as in the generic template; otherwise send() would be interrupted and the unflushed-write symptom could not be observed. The template's pytest.raises should be dropped, because a valid fix may close the file under a shield and deliver the cancellation only at the next checkpoint.
- hidden evaluation: what the agent built this way is valid

## Recurrence

The same finding was recorded for this skill in 1 earlier lesson(s): e2-a995cdf-off-1-L3.

## Candidate generalisation

When using strategy `pre-cancelled-scope`: The scope must be cancelled after send() rather than before the whole block as in the generic template; otherwise send() would be interrupted and the unflushed-write symptom could not be observed. The template's pytest.raises should be dropped, because a valid fix may close the file under a shield and deliver the cancellation only at the next checkpoint.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
