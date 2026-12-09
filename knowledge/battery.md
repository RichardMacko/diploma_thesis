# Test-pattern battery

General interruption-safety test patterns. For every repository the model picks the patterns that fit
its components and builds concrete tests from them. `asr review` adds or updates patterns; you may also
edit them here by hand. Keep the text general: no project, class or file names.

## P1: Waiter cancelled right after the hand-off

A task waits for a resource (slot, connection, item, notification). The holder releases it and the
component hands it to the waiter; the waiter is cancelled before it resumes. The resource must not be
lost: it is passed on or returned, and the next request still gets through.

- fits: a component with a queue of waiting tasks and a hand-off on release or notify (pool, limiter, semaphore, condition, queue)
- techniques: cancelled-after-signal
- invariants: resource-released, cancellation-propagated, no-hang
- note: if the component exposes a call that runs its waker without suspending (e.g. a zero-amount acquire, a notify), use it to perform the hand-off and cancel the chosen waiter on the next line; for time-driven components mock the loop clock and advance it right before the trigger.

### Test skeleton

```python
async def test_waiter_cancelled_right_after_hand_off():
    component = make_full_component()
    with mocked_clock() as clock:
        a = start_waiter(component); await settle()
        b = start_waiter(component); await settle()
        clock.advance(enough_for_one())
        await component.non_suspending_trigger()   # hand-off to a, a not resumed
        a.cancel()                                  # no await in between
        await settle()
        snapshot = (a.cancelled(), b.done(), free_capacity(component))
        await cleanup([a, b])
    assert snapshot[1], "no-hang: capacity handed to the cancelled waiter was lost"
```

- key: battery:waiter-cancelled-after-hand-off
- added: 2026-12-08
- updated: 2026-12-09
- source: seed (anyio Condition/limiter tasks; httpcore pool run 20261208T205728Z-httpcore-repo), 20261208T223736Z-aiolimiter-repo

## P2: Waiter cancelled while it waits in the queue

A task queues for a resource and is cancelled while it waits. Its queue entry must disappear, so that it
neither blocks the head of the queue nor receives a resource later.

- fits: any waiting queue (pool, limiter, lock, semaphore, condition)
- techniques: cancel-at-await-point
- invariants: resource-released, cancellation-propagated, no-hang

### Test skeleton

```python
async def test_waiter_cancelled_while_queued():
    component = make_component(capacity=1)
    async with anyio.create_task_group() as tg:
        async with component.acquire():
            scope = anyio.CancelScope()
            tg.start_soon(waiter, component, scope)
            await wait_all_tasks_blocked()
            scope.cancel()
            await wait_all_tasks_blocked()
    assert queue_is_empty(component), "resource-released: cancelled waiter left in the queue"
    assert await completes(component), "no-hang: queue blocked by a cancelled waiter"
```

- key: battery:waiter-cancelled-while-queued
- added: 2026-12-08
- source: seed (anyio limiter task; httpcore pool run 20261208T205728Z-httpcore-repo)

## P3: Cleanup that takes a lock or awaits, under a pending cancellation

Cleanup in `except`, `finally`, `aclose()` or `__aexit__` that acquires a lock or awaits is skipped exactly when cancellation is the reason it runs. Test it twice: cancel at the await just before it, and leave the block with the cancellation already pending. A typical correct fix runs the cleanup shielded (and bounded) and re-raises.

- fits: cleanup code that acquires a lock or awaits (`async with lock`, a goodbye/terminate request, a flush) in except/finally/aclose/__aexit__
- techniques: cancel-at-await-point, pre-cancelled-scope
- invariants: resource-released, state-consistent, cancellation-propagated
- note: if the correct fix shields the cleanup, the cancellation arrives at the next checkpoint, not from the call itself; assert propagation after an explicit checkpoint
- note: when the cleanup is a network request (terminate/close/goodbye), an in-process transport may deliver it to the peer before the caller first suspends, so the bug is invisible. Drive it over a path with real I/O checkpoints (a loopback server) and assert the effect on the peer, with a normal-exit twin as differential evidence.

### Test skeleton

```python
@pytest.mark.parametrize('cancel', [False, True])
async def test_goodbye_reaches_the_peer_however_the_context_exits(cancel):
    async with loopback_peer() as peer:
        reached_after = False
        with anyio.CancelScope() as scope:
            async with open_client(peer.url) as client:
                await client.handshake()
                if cancel:
                    scope.cancel()               # teardown runs with the cancellation pending
            await anyio.lowlevel.checkpoint()
            reached_after = True
        still_open = await peer.session_open(client.session_id)
    assert scope.cancelled_caught is cancel and reached_after is not cancel, 'cancellation-propagated'
    assert not still_open, 'resource-released: the peer still holds the session after the client exited'
```

- key: battery:cleanup-under-pending-cancellation
- added: 2026-12-08
- updated: 2026-12-09
- source: seed (httpcore pool run 20261208T205728Z-httpcore-repo), 20261209T093451Z-mcp-sdk-repo

## P4: Cancelled while the component frees room for the request

The component closes or evicts something on behalf of the request (idle connection, expired entry) and
the request is cancelled during that close. Nothing half-closed may stay behind, and the request must
not stay at the head of the queue.

- fits: make-room logic that awaits a close before removing the object from its container
- techniques: cancel-during-cleanup
- invariants: resource-released, state-consistent, no-hang
- note: also check end-to-end progress with a fresh request: fixing the first leftover can expose a second one

### Test skeleton

```python
async def test_cancel_while_making_room_leaves_component_usable():
    component = make_component(capacity=1)
    await fill_with_idle_entry(component)
    with anyio.CancelScope() as scope:
        await request_needing_eviction(component, cancel_during_close=scope)
    assert not half_closed_entries(component), "state-consistent: closed entry left in the container"
    assert await completes(component), "no-hang: component unusable after a cancelled eviction"
```

- key: battery:cancel-while-making-room
- added: 2026-12-08
- source: seed (httpcore pool run 20261208T205728Z-httpcore-repo)

## P5: Cancelled between acquiring and establishing

A resource is reserved (slot, socket, record, a context entered into an exit stack) and then set up by awaits (connect, handshake, initialize). A cancellation during the set-up must release the reservation and close what was opened.

- fits: an acquire followed by awaited set-up before the resource is usable (connect, handshake, open, initialize), especially multi-step connectors that enter several async context managers into an exit stack
- techniques: cancel-at-await-point
- invariants: resource-released, cancellation-propagated, no-hang
- note: compare exception clauses of sibling implementations; an `except Exception` where a sibling uses `except BaseException` marks a place where cancellation skips the release
- note: when the skipped cleanup would have exited task groups entered on the caller's task, the public symptom is a RuntimeError ('cancel scope that isn't the current task's current cancel scope') at the caller's next scope exit; catch it in the test and assert it is absent. The broken task also poisons a shared per-module event loop, so run differential neighbours in isolation.
- note: repair by catching BaseException and closing the stack; do not wrap that unwinding in a new shielded CancelScope - it would sit inside the still-entered task-group scope and break LIFO exit.

### Test skeleton

```python
async def test_connect_cancelled_during_setup_unwinds():
    setup_in_flight = anyio.Event()
    unwind_error = None
    try:
        with anyio.CancelScope() as scope:
            async with anyio.create_task_group() as tg:
                tg.start_soon(cancel_when, setup_in_flight, scope)
                await connector.connect(stalling_peer(signal=setup_in_flight))
    except RuntimeError as exc:
        unwind_error = exc
    assert unwind_error is None, f'resource-released: half-built connection left entered: {unwind_error!r}'
    assert scope.cancelled_caught, 'cancellation-propagated'
    assert connector.connections == [], 'state-consistent'
```

- key: battery:cancel-between-acquire-and-establish
- added: 2026-12-08
- updated: 2026-12-09
- source: seed (anyio connect task; httpcore pool run 20261208T205728Z-httpcore-repo), 20261209T093451Z-mcp-sdk-repo

## P6: Entering or cleaning up in an already cancelled scope

The operation starts, or its cleanup starts, while the surrounding scope is already cancelled. Cleanup
must still release the resource (file, directory, handle) and the cancellation must reach the caller.

- fits: context managers and close methods that release external resources
- techniques: pre-cancelled-scope
- invariants: resource-released, cancellation-propagated

### Test skeleton

```python
async def test_cleanup_in_cancelled_scope_releases_resource():
    with anyio.CancelScope() as scope:
        scope.cancel()
        async with open_resource() as res:
            handle = res
    assert released(handle), "resource-released: cleanup skipped in a cancelled scope"
```

- key: battery:already-cancelled-scope
- added: 2026-12-08
- source: seed (anyio temporary-directory and file-stream tasks)

## P7: Zero or already expired deadline on an operation that need not wait

A timeout of 0 (or a deadline already in the past) means "do not wait". An operation that can complete
at once (a free slot, an item already there, a set event) must succeed; only an operation that would
have to wait may time out. Also try the boundary values: 0, None, a very small positive value.

- fits: any public timeout or deadline parameter, and waits guarded by fail_after/move_on_after/wait_for
- techniques: zero-or-expired-deadline
- invariants: no-spurious-interruption, resource-released

### Test skeleton

```python
async def test_zero_timeout_succeeds_when_no_wait_is_needed():
    component = make_component(capacity=1)           # idle: nothing to wait for
    result = await component.acquire_or_request(timeout=0)
    assert result.ok, "no-spurious-interruption: timed out although no wait was needed"

async def test_zero_timeout_times_out_when_a_wait_is_needed():
    component = make_component(capacity=1)
    async with component.acquire():
        with pytest.raises(TimeoutError_of_the_project):
            await component.acquire_or_request(timeout=0)
    assert await completes(component), "resource-released: timed-out request left state behind"
```

- key: battery:zero-or-expired-deadline
- added: 2026-12-08
- source: seed (added after the httpcore run missed a zero-timeout bug; that task was then moved to development)

## P8: Exception injected mid-operation

A callback, body iterator or inner stream raises in the middle of the operation. The original exception
must reach the caller unchanged and the resource must be released.

- fits: operations that consume user callbacks, iterators or streams
- techniques: exception-injection
- invariants: original-exception-preserved, resource-released, no-hang

### Test skeleton

```python
class Injected(Exception): ...

async def test_injected_error_preserved_and_released():
    component = make_component(capacity=1)
    with pytest.raises(Injected):
        await component.run(failing_callback(Injected("x")))
    assert not busy(component), "resource-released after an injected error"
    assert await completes(component), "no-hang"
```

- key: battery:exception-injected-mid-operation
- added: 2026-12-08
- source: seed (httpcore pool run 20261208T205728Z-httpcore-repo)

## P9: State registered in a shared table before an unguarded hand-off await

A handler registers per-operation state in a table shared by the component (a response channel, a writer, a waiter entry keyed by request id) and then awaits a hand-off into a bounded or zero-buffer channel BEFORE entering the try/finally that unregisters it. A cancellation at that await (the consumer is busy, or the scope is already cancelled - the send is itself a checkpoint) leaves the entry registered for the component's lifetime; it grows by one per cancelled operation.
- fits: request routers, multiplexers and session transports that keep a dict of per-request channels and hand the request to a consumer loop through a memory stream / queue
- techniques: pre-cancelled-scope, cancel-at-await-point
- invariants: resource-released, cancellation-propagated
- note: start with the already cancelled scope - it needs no ordering and hits the hand-off checkpoint; then park the hand-off by not reading the consumer side. Compare sibling paths of the same handler (another response mode): a path whose registration happens inside the task that owns the finally usually holds and is good differential evidence. The table is often private; look for the project's own test asserting it is empty after a failure.

### Test skeleton

```python
async def test_cancelled_handoff_leaves_no_registered_state():
    component = make_component()
    async with component.running() as consumer_side:   # nobody reads consumer_side
        with anyio.CancelScope() as scope:
            scope.cancel()
            await component.handle(make_operation(id='op-1'))
        leaked = dict(registered_entries(component))       # snapshot before teardown clears it
    assert scope.cancelled_caught, 'cancellation-propagated'
    assert leaked == {}, f'resource-released: entries {list(leaked)} stay registered after the cancelled operation'
```

- key: battery:state-registered-in-a-shared-table-befor
- added: 2026-12-09
- source: 20261209T093451Z-mcp-sdk-repo
