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
- seen in: f4-anyio-d517ee1-1 (anyio-d517ee1), e3-anyio-4666df3-exp-1 (anyio-4666df3), e3-anyio-4666df3-exp-2 (anyio-4666df3)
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
- seen in: 20261207T173622Z-anyio-c237c32 (anyio-c237c32), e3-anyio-4666df3-exp-1 (anyio-4666df3), e3-anyio-4666df3-exp-2 (anyio-4666df3)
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

## E10: A signalled waiter that gets cancelled should pass the notification on

The skill has no lost wake-up pattern, and shielding or releasing in `finally` does not apply directly to a pending notification. In the waiter's cancellation handler, detect that it was already signalled. If capacity is still free and someone is queued, synchronously signal the next waiter, then re-raise. Cover every notifier that can select a waiter. Applies when: Locks, semaphores, limiters, pools or conditions where the notifier dequeues and signals a waiter but the resource is taken only after the waiter resumes.

- kind: lesson
- stage: repair
- skill: interruption-safety-repair-patterns
- confidence: observed
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during
- seen in: e3-anyio-4666df3-exp-2 (anyio-4666df3)
- key: interruption-safety-repair-patterns/reflection:repair:a-signalled-waiter-that-gets-cancelled-s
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
