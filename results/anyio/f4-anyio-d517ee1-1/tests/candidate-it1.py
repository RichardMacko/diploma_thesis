from __future__ import annotations

import asyncio
from typing import Any

import pytest

from anyio import (
    CancelScope,
    Lock,
    Semaphore,
    create_task_group,
    get_cancelled_exc_class,
    move_on_after,
    wait_all_tasks_blocked,
)

pytestmark = pytest.mark.anyio

KINDS = [pytest.param("lock", id="lock"), pytest.param("semaphore", id="semaphore")]


def _make(kind: str) -> Any:
    return Lock() if kind == "lock" else Semaphore(1)


def _is_free(kind: str, prim: Any) -> bool:
    if kind == "lock":
        return not prim.locked() and not prim.statistics().locked
    return bool(prim.value == 1)


async def _waiter(prim: Any, scope: CancelScope, name: str, order: list[str]) -> None:
    with scope:
        await prim.acquire()
        order.append(name)
        prim.release()


async def _start_blocked_waiters(
    tg: Any, prim: Any, scopes: list[CancelScope], order: list[str]
) -> None:
    for i, scope in enumerate(scopes):
        tg.start_soon(_waiter, prim, scope, f"w{i}", order)
        # Wait after each start so that the queue order is deterministic
        await wait_all_tasks_blocked()

    assert prim.statistics().tasks_waiting == len(scopes), (
        "setup: all waiters should be parked in acquire() and counted as waiting"
    )


async def _native_waiter(
    prim: Any,
    name: str,
    order: list[str],
    outcomes: dict[str, str],
    tasks: dict[str, Any],
) -> None:
    # Records the asyncio task so the test can call the native Task.cancel()
    tasks[name] = asyncio.current_task()
    try:
        await prim.acquire()
    except asyncio.CancelledError:
        outcomes[name] = "cancelled"
        return
    except BaseException as exc:  # noqa: BLE001 - recorded for the assertion
        outcomes[name] = type(exc).__name__
        return

    outcomes[name] = "acquired"
    order.append(name)
    prim.release()


async def _acquire_with_native_cancel_at_checkpoint(
    prim: Any, outcomes: list[str]
) -> None:
    task = asyncio.current_task()
    assert task is not None
    # Queued before acquire() yields in its shielded checkpoint, so the native
    # cancellation is delivered exactly while the primitive is already taken.
    asyncio.get_running_loop().call_soon(task.cancel)
    try:
        await prim.acquire()
    except asyncio.CancelledError:
        outcomes.append("cancelled")
        return

    outcomes.append("returned")


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("cancelled", [1, 2])
async def test_acquire_after_cancel_and_release_without_checkpoint_does_not_hang(
    kind: str, cancelled: int
) -> None:
    prim = _make(kind)
    order: list[str] = []
    scopes = [CancelScope() for _ in range(cancelled)]
    async with create_task_group() as tg:
        await prim.acquire()
        await _start_blocked_waiters(tg, prim, scopes, order)

        # Cancel the waiters and release with no checkpoint in between, so that
        # the cancelled waiters have not yet run their cancellation handlers
        for scope in scopes:
            scope.cancel()

        prim.release()

        with move_on_after(1) as timeout_scope:
            await prim.acquire()

        assert not timeout_scope.cancelled_caught, (
            "no-hang invariant violated: acquire() on a free primitive blocked "
            "because cancelled waiters were still queued"
        )
        prim.release()

    assert prim.statistics().tasks_waiting == 0, (
        "state-consistent invariant violated: tasks_waiting still counts "
        "cancelled waiters"
    )
    assert _is_free(kind, prim), "resource-released invariant violated: primitive held"
    assert order == [], "a cancelled waiter must never acquire the primitive"
    for scope in scopes:
        assert scope.cancelled_caught, (
            "cancellation-propagated invariant violated: waiter scope did not "
            "observe the cancellation"
        )


@pytest.mark.parametrize("kind", KINDS)
async def test_state_consistent_after_cancel_release_and_cancellation_handling(
    kind: str,
) -> None:
    prim = _make(kind)
    order: list[str] = []
    scopes = [CancelScope(), CancelScope()]
    async with create_task_group() as tg:
        await prim.acquire()
        await _start_blocked_waiters(tg, prim, scopes, order)

        for scope in scopes:
            scope.cancel()

        prim.release()
        await wait_all_tasks_blocked()

        assert prim.statistics().tasks_waiting == 0, (
            "state-consistent invariant violated: tasks_waiting counts cancelled "
            "waiters after cancellation was handled"
        )
        assert _is_free(kind, prim), (
            "resource-released invariant violated: a cancelled waiter holds the "
            "primitive or the semaphore value was not restored"
        )

        with move_on_after(1) as timeout_scope:
            await prim.acquire()

        assert not timeout_scope.cancelled_caught, (
            "no-hang invariant violated: acquire() on a free primitive blocked"
        )
        prim.release()

    assert _is_free(kind, prim), "resource-released invariant violated at the end"
    assert all(s.cancelled_caught for s in scopes), (
        "cancellation-propagated invariant violated"
    )


@pytest.mark.parametrize("kind", KINDS)
async def test_cancelling_middle_waiter_keeps_fifo_order_of_remaining(
    kind: str,
) -> None:
    prim = _make(kind)
    order: list[str] = []
    scopes = [CancelScope() for _ in range(4)]
    async with create_task_group() as tg:
        await prim.acquire()
        await _start_blocked_waiters(tg, prim, scopes, order)

        scopes[1].cancel()
        prim.release()

    assert order == ["w0", "w2", "w3"], (
        f"FIFO invariant violated: remaining waiters served as {order}"
    )
    assert scopes[1].cancelled_caught, "cancellation-propagated invariant violated"
    assert prim.statistics().tasks_waiting == 0, (
        "tasks_waiting must equal the number of live waiters (0)"
    )
    assert _is_free(kind, prim), "resource-released invariant violated"


@pytest.mark.parametrize("kind", KINDS)
async def test_cancel_after_handoff_passes_ownership_to_next_waiter(
    kind: str,
) -> None:
    prim = _make(kind)
    order: list[str] = []
    scopes = [CancelScope(), CancelScope()]
    async with create_task_group() as tg:
        await prim.acquire()
        await _start_blocked_waiters(tg, prim, scopes, order)

        # w0 is handed the primitive, then cancelled before it gets to run
        prim.release()
        scopes[0].cancel()

        with move_on_after(1) as timeout_scope:
            while "w1" not in order:
                await wait_all_tasks_blocked()
                if "w1" in order:
                    break
                # Nothing runnable is left; the hand-off was lost
                break

        assert not timeout_scope.cancelled_caught
        assert "w1" in order, (
            "hand-off invariant violated: the surviving waiter was never served "
            "after the cancelled waiter had been handed the primitive"
        )

    assert scopes[0].cancelled_caught or "w0" in order, (
        "cancellation-propagated invariant violated: the cancelled waiter neither "
        "observed the cancellation nor acquired"
    )
    assert prim.statistics().tasks_waiting == 0, "state-consistent invariant violated"
    assert _is_free(kind, prim), (
        "resource-released invariant violated: hand-off to cancelled waiter leaked "
        "the primitive"
    )


@pytest.mark.parametrize("kind", KINDS)
async def test_acquire_on_free_primitive_in_cancelled_scope_raises_and_stays_free(
    kind: str,
) -> None:
    prim = _make(kind)
    with CancelScope() as scope:
        scope.cancel()
        with pytest.raises(get_cancelled_exc_class()):
            await prim.acquire()

    assert scope.cancelled_caught, (
        "cancellation-propagated invariant violated: scope did not see cancellation"
    )
    assert _is_free(kind, prim), (
        "resource-released invariant violated: acquire() in a cancelled scope took "
        "the primitive"
    )
    assert prim.statistics().tasks_waiting == 0, "state-consistent invariant violated"

    with move_on_after(1) as timeout_scope:
        await prim.acquire()

    assert not timeout_scope.cancelled_caught, "no-hang invariant violated"
    prim.release()
    assert _is_free(kind, prim)


@pytest.mark.parametrize("kind", KINDS)
async def test_native_cancel_during_fast_path_checkpoint_propagates_and_releases(
    kind: str, anyio_backend_name: str
) -> None:
    # asyncio-specific: the code path under test is the asyncio backend's handling of
    # a native Task.cancel() delivered while the primitive has just been taken.
    if anyio_backend_name != "asyncio":
        pytest.skip("asyncio backend only")

    prim = _make(kind)
    outcomes: list[str] = []
    async with create_task_group() as tg:
        tg.start_soon(_acquire_with_native_cancel_at_checkpoint, prim, outcomes)

    assert outcomes == ["cancelled"], (
        "cancellation-propagated invariant violated: acquire() did not raise the "
        f"cancellation delivered at its checkpoint (outcome: {outcomes})"
    )
    assert _is_free(kind, prim), (
        "resource-released invariant violated: primitive taken by the cancelled "
        "acquire() was not released"
    )
    assert prim.statistics().tasks_waiting == 0, "state-consistent invariant violated"

    with move_on_after(1) as timeout_scope:
        await prim.acquire()

    assert not timeout_scope.cancelled_caught, (
        "no-hang invariant violated: primitive unusable after cancelled acquire()"
    )
    prim.release()


@pytest.mark.parametrize("kind", KINDS)
async def test_native_cancel_of_waiter_after_handoff_passes_primitive_on(
    kind: str, anyio_backend_name: str
) -> None:
    # asyncio-specific: anyio's CancelScope.cancel() does not cancel a task whose
    # wake-up future is already resolved, so the "handed the primitive and then
    # cancelled" window can only be hit with a native Task.cancel().
    if anyio_backend_name != "asyncio":
        pytest.skip("asyncio backend only")

    prim = _make(kind)
    order: list[str] = []
    outcomes: dict[str, str] = {}
    tasks: dict[str, Any] = {}
    async with create_task_group() as tg:
        await prim.acquire()
        for name in ("w0", "w1"):
            tg.start_soon(_native_waiter, prim, name, order, outcomes, tasks)
            await wait_all_tasks_blocked()

        assert prim.statistics().tasks_waiting == 2, "setup: both waiters parked"

        # Hand over to w0 (its future is now resolved), then cancel w0 natively
        # before it has had a chance to run.
        prim.release()
        tasks["w0"].cancel()

        await wait_all_tasks_blocked()
        # Unblock a stuck w1 so a failure is reported instead of hanging
        tg.cancel_scope.cancel()

    assert outcomes.get("w0") == "cancelled", (
        "cancellation-propagated invariant violated: the natively cancelled waiter "
        f"ended with {outcomes.get('w0')!r}"
    )
    assert outcomes.get("w1") == "acquired" and order == ["w1"], (
        "hand-off invariant violated: the primitive handed to the cancelled waiter "
        f"was not passed on (outcomes={outcomes}, order={order})"
    )
    assert prim.statistics().tasks_waiting == 0, "state-consistent invariant violated"
    assert _is_free(kind, prim), (
        "resource-released invariant violated: primitive leaked by the cancelled "
        "waiter that had been handed it"
    )