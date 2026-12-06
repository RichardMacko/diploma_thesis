# Experiment f4-httpcore-bfe97bc-2

- **Task:** `httpcore-bfe97bc` - A pool timeout of 0 raises PoolTimeout even when a connection is immediately available
- **Upstream:** https://github.com/encode/httpcore.git @ `bfe97bcb9fe7`
- **Status:** agent-incomplete (180.0 s)
- **Model:** claude-code / claude-sonnet-5-5 - 6 calls, cost $0.256
- **Executor:** docker asr-env:0401ea2cd0f7
- **Framework:** 0.1.0 @ 9efa14ea51 (uncommitted changes: yes)
- **Skills:** async-resource-lifecycle-analysis@1.0.0, deterministic-interruption-injection@1.0.0, interruption-safety-analysis@1.0.0, interruption-safety-repair-patterns@1.0.0, invariant-test-generation@1.0.0, regression-validation-review@1.0.0, test-evaluation-mutation@1.0.0

## Outcome (agent-side, real executions)

| Check | Result |
|---|---|
| Test reproduces bug on buggy snapshot | yes |
| Repair makes the test pass (stable) | no |
| Mutation score of final test on repaired code | None (None) |
| Test improvement iterations accepted | None |
| Regression validation | None |

## Analysis

- Trigger: **timeout**, timing: **before**, resource: **Pool connection acquisition: the RequestStatus entry in the pool's request queue and the connection assigned to it**
- Consequences: no-hang, state-consistent, resource-released
- Summary: A pool timeout of 0 makes the connection wait run in an already-expired timeout scope, so a level-triggered cancellation at the first checkpoint raises PoolTimeout even though a connection was already assigned. The suspected defects are in AsyncConnectionPool.handle_async_request / RequestStatus.wait_for_connection and the backend Event.wait; a test should check both the immediate success and that no pool slot leaks after a real PoolTimeout.

## Strategy selection

Rule-based candidates: `timeout-expiry` (5), `pre-cancelled-scope` (3), `early-close` (2), `exception-injection` (2), `cancel-at-await-point` (1)

Chosen: **timeout-expiry** - The bug is triggered by a timeout that is already expired at the start of the operation: pool timeout 0 makes the connection wait run inside an already-expired deadline scope (fail_after(0) in the backend Event.wait), so the first checkpoint raises PoolTimeout even though a connection was already assigned. The 'timeout-expiry' strategy reproduces exactly this path through the public API (extensions={'timeout': {'pool': 0}}), so no sleeps or races are needed. The deadline is a deterministic input, not a timing race. It exercises the real timeout-to-PoolTimeout mapping, which a plain cancel scope would not do (a pre-cancelled scope raises the backend's Cancelled exception, not PoolTimeout). The test is applied in two cases: (1) idle pool, where success is expected (this fails on buggy code), and (2) busy pool (max_connections=1 with an unfinished streamed response), where PoolTimeout is legitimately expected. Case 2 checks that the timeout path still works and does not leak the slot. Here the strategy is adapted: the already-expired deadline is supplied by the library's own timeout extension rather than by wrapping the call in move_on_after(0), because the outer scope would raise/swallow the exception itself and hide the PoolTimeout/response distinction.

- rejected `pre-cancelled-scope`: It would raise the backend's cancellation exception at the first checkpoint, not PoolTimeout. It does not go through the timeout-mapping path (fail_after + map_exceptions) where the bug is suspected, and the expected behaviour here is 'succeeds', not 'is cancelled'. It could also produce a failure for the wrong reason (the whole operation is cancelled, not only the pool wait).
- rejected `early-close`: No stream or generator is closed early in the failing scenario. Streaming a response is only used as setup to make the pool busy in the secondary case, not as the interruption.
- rejected `exception-injection`: The bug is not caused by an I/O primitive raising. The timeout is raised by the pool's own wait with a zero deadline. Monkeypatching would replace the very behaviour under test (Event.wait) and would not show a real defect.

## Skill selection per stage

- **analysis**: interruption-safety-analysis@1.0.0, async-resource-lifecycle-analysis@1.0.0
- **strategy**: deterministic-interruption-injection@1.0.0, interruption-safety-analysis@1.0.0
- **test-generation**: deterministic-interruption-injection@1.0.0, invariant-test-generation@1.0.0
- **repair**: interruption-safety-repair-patterns@1.0.0

## Test generation

- attempt 1: accepted - fails on buggy code (assertion) in 6 test(s)

## Repair

- attempt 1: the reproducing test does not pass reliably on the repaired code (['fail', 'fail', 'fail'])
- attempt 2: the reproducing test does not pass reliably on the repaired code (['fail', 'fail', 'fail'])
- attempt 3: the reproducing test does not pass reliably on the repaired code (['fail', 'fail', 'fail'])

## Hidden evaluation (oracle; not visible to the agent)

Reference fix: `c353ce297502` encode/httpcore#688

| Check | Result |
|---|---|
| Agent test on upstream buggy / fixed | fails-on-fixed |
| Agent test vs. mutants of upstream fix | n/a |
| Hidden upstream tests vs. same mutants | n/a |
| Hidden upstream tests on agent repair | n/a |
| Oracle sanity (hidden tests fail on buggy) | yes |
| Agent changed the same functions as upstream | n/a |

## Limitations of this run

- Mutation results cover only the implemented operators within the stated scope; survivors may be equivalent.
- Agent-side validation uses the agent's own repair as the 'fixed' version; ground truth is only in the hidden evaluation.
- Results of a single run with a stochastic model; repeat runs before drawing conclusions.
