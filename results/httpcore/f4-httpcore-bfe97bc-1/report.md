# Experiment f4-httpcore-bfe97bc-1

- **Task:** `httpcore-bfe97bc` - A pool timeout of 0 raises PoolTimeout even when a connection is immediately available
- **Upstream:** https://github.com/encode/httpcore.git @ `bfe97bcb9fe7`
- **Status:** error (162.0 s)
- **Model:** claude-code / claude-sonnet-5-5 - 6 calls, cost $0.2816
- **Executor:** docker asr-env:0401ea2cd0f7
- **Framework:** 0.1.0 @ 9efa14ea51 (uncommitted changes: yes)
- **Skills:** async-resource-lifecycle-analysis@1.0.0, deterministic-interruption-injection@1.0.0, interruption-safety-analysis@1.0.0, interruption-safety-repair-patterns@1.0.0, invariant-test-generation@1.0.0, regression-validation-review@1.0.0, test-evaluation-mutation@1.0.0

## Error

```
KeyError: 'file'
Traceback (most recent call last):
  File "<root>\src\asr\pipeline.py", line 115, in run_experiment
    repair = generate_repair(ctx, analysis, test)
  File "<root>\src\asr\agent\repair.py", line 88, in generate_repair
    files = {e["file"]: ctx.sandbox.read(e["file"]) for e in edits if ctx.sandbox.exists(e.get("file", ""))}
             ~^^^^^^^^
KeyError: 'file'

```

## Outcome (agent-side, real executions)

| Check | Result |
|---|---|
| Test reproduces bug on buggy snapshot | yes |
| Repair makes the test pass (stable) | n/a |
| Mutation score of final test on repaired code | None (None) |
| Test improvement iterations accepted | None |
| Regression validation | None |

## Analysis

- Trigger: **timeout**, timing: **before**, resource: **pool slot / connection assignment for a queued request (the pool status object waiting on its connection-acquired event)**
- Consequences: state-consistent, resource-released, cancellation-propagated
- Summary: A pool timeout of 0 appears to be applied to the connection wait even when a connection has already been assigned, so an expired-deadline wait raises PoolTimeout before any real waiting is needed (hypothesis: a zero-deadline cancel scope or a zero-timeout event wait). The tests should assert that an idle pool serves the request with pool=0, that PoolTimeout is raised only when the pool is truly exhausted, and that the pool's queue and connections stay consistent afterwards, on both sync and async pools and on asyncio and trio.

## Strategy selection

Rule-based candidates: `timeout-expiry` (5), `pre-cancelled-scope` (3), `early-close` (2), `exception-injection` (2), `cancel-at-await-point` (1)

Chosen: **timeout-expiry** - The trigger is a timeout, and the defect is that a zero (already-expired) deadline is applied to a wait that needs no waiting. The bug is therefore reproduced by the timeout itself: the public API accepts extensions={'timeout': {'pool': 0}}, which is exactly an already-expired deadline. No scope has to be cancelled from outside, and no timing race is involved. The test drives the pool through its own timeout parameter, so it exercises the real code path (the deadline-based wait in wait_for_connection / the event wrapper) and fails on the buggy code with an unexpected PoolTimeout. Facts vs hypotheses: that PoolTimeout is raised with pool=0 on an idle pool is stated in the report. Which line raises it (a zero-deadline scope around the event wait, or a falsy check on 0) is a hypothesis, and this test does not depend on it. Note the adaptation: the template's `with move_on_after(0)` wrapped around the operation is not used, because it would cancel the whole request and mask the bug. The expired deadline is injected via the pool timeout extension instead.

- rejected `pre-cancelled-scope`: Cancelling an outer scope before the call would make the request fail for any pool, idle or not, and would test cancellation propagation rather than the reported bug. The report is about the pool's own timeout=0 handling, not external cancellation. It could serve as a secondary check that cancellation still propagates, but it does not reproduce the bug.
- rejected `early-close`: No stream or generator is closed early. The only close involved is releasing a held response to set up the exhausted-pool case, which is test setup, not the interruption under test.
- rejected `exception-injection`: No I/O primitive raises. PoolTimeout comes from the pool's own deadline logic on a healthy idle pool, so stubbing I/O to fail would not reach the defect.

## Skill selection per stage

- **analysis**: interruption-safety-analysis@1.0.0, async-resource-lifecycle-analysis@1.0.0
- **strategy**: deterministic-interruption-injection@1.0.0, interruption-safety-analysis@1.0.0
- **test-generation**: deterministic-interruption-injection@1.0.0, invariant-test-generation@1.0.0
- **repair**: interruption-safety-repair-patterns@1.0.0

## Test generation

- attempt 1: accepted - fails on buggy code (assertion) in 2 test(s)

## Limitations of this run

- Mutation results cover only the implemented operators within the stated scope; survivors may be equivalent.
- Agent-side validation uses the agent's own repair as the 'fixed' version; ground truth is only in the hidden evaluation.
- Results of a single run with a stochastic model; repeat runs before drawing conclusions.
