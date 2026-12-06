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


def _require_asyncio() -> None:
    # Scenarios below are specific to the asyncio backend (native task.cancel(),
    # patching of the asyncio backend's shielded checkpoint).
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pytest.skip("asyncio-specific scenario")


async def _waiter(prim: Any, scope: CancelScope, name: str, order: list[str]) -> None:
    with scope:
        await prim.acquire()
        order.append(name)
        prim.release()


async def _native_waiter(prim: Any, name: str, order: list[str]) -> None:
    try:
        await prim.acquire()
    except asyncio.CancelledError:
        order.append(f"{name}:cancelled")
        raise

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
async def test_acquire_in_already_cancelled_scope_raises_and_takes_nothing(
    kind: str,
) -> None:
    # pre-cancelled-scope: the first checkpoint of acquire() must observe the
    # cancellation, before the primitive is taken
    prim = _make(kind)
    with CancelScope() as scope:
        scope.cancel()
        with pytest.raises(get_cancelled_exc_class()):
            await prim.acquire()

    assert _is_free(kind, prim), (
        "resource-released invariant violated: acquire() in a cancelled scope "
        "took the primitive"
    )
    assert prim.statistics().tasks_waiting == 0, "state-consistent invariant violated"

    # The primitive must remain fully usable
    with move_on_after(1) as timeout_scope:
        await prim.acquire()

    assert not timeout_scope.cancelled_caught, "no-hang invariant violated"
    prim.release()
    assert _is_free(kind, prim), "resource-released invariant violated at the end"


@pytest.mark.parametrize("kind", KINDS)
async def test_cancellation_inside_shielded_checkpoint_releases_and_propagates(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # exception-injection: the fast-path acquire() has already taken the primitive
    # when the shielded checkpoint is interrupted by a (native) cancellation.
    # No public observation can place a cancellation exactly there, so the
    # backend's checkpoint is replaced with a stub raising CancelledError.
    _require_asyncio()
    from anyio._backends._asyncio import AsyncIOBackend

    calls: list[int] = []

    async def raise_cancelled(cls: Any) -> None:
        calls.append(1)
        raise asyncio.CancelledError

    monkeypatch.setattr(
        AsyncIOBackend, "cancel_shielded_checkpoint", classmethod(raise_cancelled)
    )

    prim = _make(kind)
    with pytest.raises(asyncio.CancelledError):
        await prim.acquire()

    assert calls == [1], "the shielded checkpoint after taking the primitive was skipped"
    assert _is_free(kind, prim), (
        "resource-released invariant violated: cancelled acquire() kept the primitive"
    )
    assert prim.statistics().tasks_waiting == 0, "state-consistent invariant violated"


@pytest.mark.parametrize("kind", KINDS)
async def test_native_cancel_after_handoff_wakes_next_waiter(kind: str) -> None:
    # w0 is handed the primitive (its future is already resolved) and is then
    # cancelled with a native task.cancel() before it runs. The cancellation is
    # still raised at `await fut`, and the handler must pass the primitive on.
    _require_asyncio()
    prim = _make(kind)
    order: list[str] = []
    tasks: list[asyncio.Task[None]] = []
    loop = asyncio.get_running_loop()
    try:
        await prim.acquire()
        for i in range(2):
            tasks.append(loop.create_task(_native_waiter(prim, f"w{i}", order)))
            await wait_all_tasks_blocked()

        assert prim.statistics().tasks_waiting == 2, (
            "setup: both waiters should be parked and counted"
        )

        prim.release()  # hand-off to w0
        tasks[0].cancel()  # native cancellation, no checkpoint in between

        # Bounded without sleeps: returns once every task is done or blocked
        await wait_all_tasks_blocked()

        assert tasks[0].cancelled(), (
            "cancellation-propagated invariant violated: the cancelled waiter "
            "did not end with CancelledError"
        )
        assert tasks[1].done(), (
            "hand-off invariant violated: the next waiter was never woken after "
            "the waiter holding the hand-off was cancelled"
        )
        assert tasks[1].exception() is None
        assert order == ["w0:cancelled", "w1"], (
            f"unexpected service order {order}"
        )
        assert prim.statistics().tasks_waiting == 0, (
            "state-consistent invariant violated"
        )
        assert _is_free(kind, prim), (
            "resource-released invariant violated: primitive leaked by the "
            "cancelled waiter"
        )
    finally:
        for t in tasks:
            t.cancel()

        await asyncio.gather(*tasks, return_exceptions=True)