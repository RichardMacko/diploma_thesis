---
id: e4-anyio-6f122ab-exp-2-L9
run: e4-anyio-6f122ab-exp-2
task: anyio-6f122ab
skill: interruption-safety-analysis
skill_version: 1.0.0
kind: reflection-check
code: reflection:repair:check-native-task-cancel-against-shielde
stage: repair
confidence: hypothesis
source: reflection
recurrence: 1
created: 2026-12-08T18:23:00+00:00
status: open
stages: repair
trigger: cancellation
timing: during
frameworks: [anyio, asyncio, trio]
reflection: check
---
# Check native Task.cancel() against shielded re-acquire steps outside the repaired handler

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- [F33] Review - unverified: Native asyncio Task.cancel(), at either event.wait() or the lock re-acquire. All generated tests cancel through AnyIO CancelScope.
- [F39] Review - sibling path: Lock re-acquisition in the `finally` of Condition.wait() (hypothesis, asyncio backend). CancelScope(shield=True) blocks AnyIO scope cancellation but not a native Task.cancel(). If a notified waiter is natively cancelled while waiting to re-acquire the lock, the exception is...
- graded hypothesis: the model marks it as its interpretation

## Candidate generalisation

CancelScope(shield=True) blocks AnyIO scope cancellation but is suspected not to block a native asyncio Task.cancel(). When a signalled waiter must still await something, such as re-taking a lock, test native cancellation at that await as well as at the first one. Check both that the signal is forwarded and that the lock is held as the contract promises. This run only cancelled through AnyIO scopes, so the window remains untested. Applies when: An asyncio-capable primitive does further awaiting after a waiter has been signalled, and callers may use native task cancellation.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
