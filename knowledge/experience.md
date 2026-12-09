# Experience

Lessons from earlier experiments that a person approved. The agent reads this file at the start of
every run as guidance, not as rules (`--experience off` runs without it). `asr review` adds entries;
you may also edit or delete entries here by hand. Keep the text general: no file names, project names
or details of a reference fix.

## E1: `pre-cancelled-scope` on a cancellation bug (before): valid-reproduction

For a cancellation bug (before), strategy `pre-cancelled-scope` produced a test that the hidden evaluation confirmed as valid.

- kind: strategy
- stage: strategy
- skill: deterministic-interruption-injection
- confidence: confirmed
- strategy: pre-cancelled-scope
- result: valid-reproduction
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: before
- seen in: demo-anyio-1 (anyio-tempdir-cleanup-cancel), demo-anyio-2 (anyio-tempdir-cleanup-cancel)
- key: strategy-outcome:pre-cancelled-scope:valid-reproduction|cancellation|before
- added: 2026-12-07

## E2: `pre-cancelled-scope` on a cancellation bug (during-cleanup): valid-reproduction

For a cancellation bug (during-cleanup), strategy `pre-cancelled-scope` produced a test that the hidden evaluation confirmed as valid.

- kind: strategy
- stage: strategy
- skill: deterministic-interruption-injection
- confidence: confirmed
- strategy: pre-cancelled-scope
- result: valid-reproduction
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during-cleanup
- seen in: e2-a995cdf-exp-1 (anyio-a995cdf), e2-a995cdf-off-1 (anyio-a995cdf)
- key: strategy-outcome:pre-cancelled-scope:valid-reproduction|cancellation|during-cleanup
- added: 2026-12-07

## E3: `cancel-at-await-point` on a timeout bug (during): valid-reproduction

For a timeout bug (during), strategy `cancel-at-await-point` produced a test that the hidden evaluation confirmed as valid.

- kind: strategy
- stage: strategy
- skill: deterministic-interruption-injection
- confidence: confirmed
- strategy: cancel-at-await-point
- result: valid-reproduction
- frameworks: anyio, asyncio, trio
- trigger: timeout
- timing: during
- seen in: 20261207T173622Z-anyio-c237c32 (anyio-c237c32)
- key: strategy-outcome:cancel-at-await-point:valid-reproduction|timeout|during
- added: 2026-12-07

## E4: `cancel-at-await-point` on a cancellation bug (during): valid-reproduction

For a cancellation bug (during), strategy `cancel-at-await-point` produced a test that the hidden evaluation confirmed as valid.

- kind: strategy
- stage: strategy
- skill: deterministic-interruption-injection
- confidence: confirmed
- strategy: cancel-at-await-point
- result: valid-reproduction
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during
- seen in: f4-anyio-d517ee1-1 (anyio-d517ee1), e3-anyio-4666df3-exp-1 (anyio-4666df3), e3-anyio-4666df3-exp-2 (anyio-4666df3), e4-anyio-6f122ab-exp-1 (anyio-6f122ab), e4-anyio-6f122ab-exp-2 (anyio-6f122ab), e4-anyio-6f122ab-off-1 (anyio-6f122ab), e4-anyio-6f122ab-off-2 (anyio-6f122ab)
- key: strategy-outcome:cancel-at-await-point:valid-reproduction|cancellation|during
- added: 2026-12-07
- updated: 2026-12-08

## E5: The agent had to adapt the template of strategy `pre-cancelled-scope`

For a bug that occurs while a resource is being closed (cleanup or context-manager exit), cancel the scope as the last statement inside the block, after the work whose effect must survive, not before the operation. Do not wrap the call in pytest.raises inside the cancelled scope: it catches the cancellation before the scope does. Do not add an extra checkpoint after the call either: it delivers the cancellation itself and hides whether the operation propagated it. Instead set a flag right after the call and assert that it stayed unset and that scope.cancelled_caught is True.

- kind: lesson
- stage: strategy, test-generation
- skill: deterministic-interruption-injection
- confidence: observed
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during-cleanup
- seen in: e2-a995cdf-exp-1 (anyio-a995cdf), e2-a995cdf-off-1 (anyio-a995cdf)
- key: deterministic-interruption-injection/skill-feedback:template:pre-cancelled-scope
- added: 2026-12-07

## E6: `pre-cancelled-scope` on a cancellation bug (during-cleanup): reproduced-unverified

For a cancellation bug (during-cleanup), strategy `pre-cancelled-scope` produced a test that failed on the buggy code (no oracle to verify it).

- kind: strategy
- stage: strategy
- skill: deterministic-interruption-injection
- confidence: observed
- strategy: pre-cancelled-scope
- result: reproduced-unverified
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during-cleanup
- seen in: f6-anyio-f6a15f6-713c98-1 (anyio-f6a15f6-713c98)
- key: strategy-outcome:pre-cancelled-scope:reproduced-unverified|cancellation|during-cleanup
- added: 2026-12-07

## E7: The agent had to adapt the template of strategy `cancel-at-await-point`

When the faulty window is right after an inner operation succeeds and before its result reaches the caller, wrap the inner call so that it completes and then cancels the caller's scope with no await in between. Blocking the wrapper on an event and cancelling from outside interrupts inside the wrapper instead, so even a fixed version would fail.

- kind: lesson
- stage: strategy, test-generation
- skill: deterministic-interruption-injection
- confidence: observed
- frameworks: anyio, asyncio, trio
- trigger: timeout
- timing: during
- seen in: 20261207T173622Z-anyio-c237c32 (anyio-c237c32), e3-anyio-4666df3-exp-1 (anyio-4666df3), e3-anyio-4666df3-exp-2 (anyio-4666df3), e4-anyio-6f122ab-exp-1 (anyio-6f122ab), e4-anyio-6f122ab-exp-2 (anyio-6f122ab), e4-anyio-6f122ab-off-1 (anyio-6f122ab), e4-anyio-6f122ab-off-2 (anyio-6f122ab)
- key: deterministic-interruption-injection/skill-feedback:template:cancel-at-await-point
- added: 2026-12-07
- updated: 2026-12-08

## E8: For a lost wake-up, cancel one queued waiter and trigger the hand-off with no await between

For a lost wake-up in a waiter queue (lock, semaphore, limiter, queue, pool): block two waiters on the primitive itself in a known order (wait_all_tasks_blocked() after starting each), give the first its own CancelScope, then in the test task cancel it and trigger the hand-off (release) with no await in between. Let the loop settle, assert the invariant (free capacity but a waiter still queued must never happen), and only then clean up the task group so a stranded waiter cannot hang the test. Cancelling the whole task group does not open this window.

- kind: lesson
- stage: test-generation
- skill: deterministic-interruption-injection
- confidence: observed
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during
- seen in: e3-anyio-4666df3-exp-1 (anyio-4666df3)
- key: deterministic-interruption-injection/reflection:test-generation:for-a-lost-wake-up-cancel-one-queued-wai
- added: 2026-12-08

## E9: State the violated invariant in the message of the assertion that fails first

Order the assertions so that the first one to fail on the buggy code checks an expected invariant, with the invariant and the observed state in its message (for example free tokens and waiting tasks). A bare progress flag (assert got_token) failing first gets the test rejected as not showing the invariant.

- kind: lesson
- stage: test-generation
- skill: invariant-test-generation
- confidence: observed
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during
- seen in: e3-anyio-4666df3-exp-1 (anyio-4666df3)
- key: invariant-test-generation/reflection:test-generation:state-the-violated-invariant-in-the-mess
- added: 2026-12-08

## E11: The agent had to adapt the Rules

When the symptom of the bug is a hang (a task stays blocked), never await the stranded task or assert inside the task group: wait_all_tasks_blocked(), snapshot the state, cancel the task group, and assert after it exits.

- kind: lesson
- stage: strategy, test-generation
- skill: deterministic-interruption-injection
- confidence: observed
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during
- seen in: e3-anyio-4666df3-exp-2 (anyio-4666df3)
- key: deterministic-interruption-injection/skill-feedback:rules
- added: 2026-12-08

## E12: Lost wake-up repair: a cancelled waiter must pass its signal on

Lost wake-up repair: when a notifier (release, notify, a capacity increase) dequeues and signals a waiter that is cancelled before it resumes, the signal is consumed by a task that will not act on it. In the waiter's exception handler, check whether it was already signalled; if so and the resource is still free, synchronously signal the next queued waiter (no await) before re-raising. Keep the existing cleanup for a waiter that was not yet signalled. Shielding or releasing in finally does not recover such a signal.

- kind: lesson
- stage: repair
- skill: interruption-safety-repair-patterns
- confidence: observed
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during
- seen in: e3-anyio-4666df3-exp-2 (anyio-4666df3), e4-anyio-6f122ab-exp-1 (anyio-6f122ab), e4-anyio-6f122ab-exp-2 (anyio-6f122ab), e4-anyio-6f122ab-off-1 (anyio-6f122ab), e4-anyio-6f122ab-off-2 (anyio-6f122ab)
- key: interruption-safety-repair-patterns/skill-feedback:patterns
- added: 2026-12-08

## E13: Also test cancellation before the wakeup and entry with an already cancelled scope

Besides the main race, add two neighbouring tests from the start: (1) the victim finishes cancelling before the signal: no stale queue entry may remain and the next signal must reach a live waiter; (2) the operation is entered with cancellation already pending while another task is queued for the same resource: assert the queued task did not get it. Asserting only that the cancellation propagates does not detect a missing entry checkpoint.

- kind: lesson
- stage: test-generation
- skill: invariant-test-generation
- confidence: observed
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during
- seen in: e4-anyio-6f122ab-off-1 (anyio-6f122ab)
- key: invariant-test-generation/reflection:test-generation:also-test-cancellation-before-the-wakeup
- added: 2026-12-08

## E14: An expired deadline only reaches the 'before' window

An already expired deadline or pre-cancelled scope only reaches the 'before' window: the operation raises at its entry checkpoint and never suspends. For a window where the task is suspended at an await ('during'), use controlled cancellation at the await point instead.

- kind: lesson
- stage: strategy, test-generation
- skill: deterministic-interruption-injection
- confidence: observed
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during
- seen in: e4-anyio-6f122ab-off-1 (anyio-6f122ab)
- key: deterministic-interruption-injection/skill-feedback:timeout-expiry-strategy-catalogue-timing-match-a
- added: 2026-12-08

## E15: Allow next-checkpoint delivery in propagation assertions

If the correct fix shields cleanup, the operation itself no longer raises the cancellation; it is delivered at the next checkpoint. Assert cancellation-propagated with a flag after an explicit checkpoint inside the cancelled scope, not as 'the call itself raised', or the fixed code fails the test.

- kind: lesson
- stage: test-generation
- skill: repository-interruption-test-suite
- confidence: hypothesis
- seen in: 20261208T205728Z-httpcore-repo (repo:httpcore)
- key: repository-interruption-test-suite/repository:test-generation:allow-next-checkpoint-delivery-in-propag
- added: 2026-12-08

## E16: Assert end-to-end progress after a cancelled resource operation

For pools and queues, besides checking the leaked resource, assert that a fresh request still completes (wait_all_tasks_blocked, snapshot, cancel). Fixing the first piece of leftover state can expose a second one (e.g. a stale queue head after the half-closed resource is removed) that only the progress check catches.

- kind: lesson
- stage: test-generation
- skill: repository-interruption-test-suite
- confidence: hypothesis
- seen in: 20261208T205728Z-httpcore-repo (repo:httpcore)
- key: repository-interruption-test-suite/repository:test-generation:assert-end-to-end-progress-after-a-cance
- added: 2026-12-08

## E17: Compare exception clauses across sibling components

When sibling implementations exist (protocol versions, plain vs proxied connections), compare their cleanup clauses. An `except Exception` where a sibling uses `except BaseException` marks a place where cancellation skips releasing a slot or marking a failed state; put a cancel-at-await-point test exactly there.

- kind: lesson
- stage: exploration
- skill: repository-interruption-test-suite
- confidence: hypothesis
- seen in: 20261208T205728Z-httpcore-repo (repo:httpcore)
- key: repository-interruption-test-suite/repository:exploration:compare-exception-clauses-across-sibling
- added: 2026-12-08

## E18: Do not use wait_for(coro, 0) for zero-deadline tests

On Python 3.12+ asyncio.wait_for with timeout <= 0 cancels a not-yet-started task regardless of the code; use asyncio.timeout(0) / timeout_at(past) so asyncio semantics are not reported as a library defect.

- kind: lesson
- stage: test-generation
- skill: repository-interruption-test-suite
- confidence: hypothesis
- seen in: 20261208T223736Z-aiolimiter-repo (repo:aiolimiter)
- key: repository-interruption-test-suite/repository:test-generation:do-not-use-wait-for-coro-0-for-zero-dead
- added: 2026-12-09

## E19: Mock the loop clock for time-driven waiter queues

For rate limiters / token buckets, patch the running loop's time() and advance it synchronously before a non-suspending trigger; timers then fire deterministically without real sleeps.

- kind: lesson
- stage: test-generation
- skill: repository-interruption-test-suite
- confidence: hypothesis
- seen in: 20261208T223736Z-aiolimiter-repo (repo:aiolimiter)
- key: repository-interruption-test-suite/repository:test-generation:mock-the-loop-clock-for-time-driven-wait
- added: 2026-12-09

## E20: Treat an untested except-Exception cleanup of an exit stack as a first target

Search for `except Exception` (often marked as not covered) whose body closes an exit stack or releases what a multi-step setup entered; cancellation is a BaseException and skips it. Put a cancel-at-await-point test at the last await of the setup.

- kind: lesson
- stage: exploration
- skill: repository-interruption-test-suite
- confidence: hypothesis
- seen in: 20261209T093451Z-mcp-sdk-repo (repo:mcp-sdk)
- key: repository-interruption-test-suite/repository:exploration:treat-an-untested-except-exception-clean
- added: 2026-12-09
