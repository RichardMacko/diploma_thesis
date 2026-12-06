---
id: demo-anyio-2-L1
run: demo-anyio-2
task: anyio-tempdir-cleanup-cancel
skill: test-evaluation-mutation
skill_version: 1.0.0
kind: success
created: 2026-12-06T13:18:36+00:00
status: open
---
# Survivor-driven refinement killed ['M05']

## Evidence

strategies ['assert-cancellation-propagated']

- M05 (test-gap): Removing `await checkpoint_if_cancelled()` makes cleanup() return normally inside an already-cancelled scope, so the caller no longer sees the pending cancellation. Observable behaviour changes, so the mutant is not equivalent. It is reachable from the bug report's scenario (cleanup() called in an already-cancelled scope). The existing propagation test misses it because it calls `await checkpoint()` right after cleanup(). That checkpoint raises the cancellation itself, whether or not cleanup() did. The other tests discard any exception through the surrounding CancelScope, which absorbs it. No test asserts that cleanup() itself raises. The fix is to call cleanup() under `pytest.raises(get_cancelled_exc_class())` inside the cancelled scope. The new test also checks the directory is removed, so the shield and cleanup invariants stay covered. Both asserts are on public behaviour.

## Candidate generalisation

Keep this operator->strategy mapping.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
