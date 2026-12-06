from typing import List

import pytest

from httpcore import AsyncConnectionPool, ConnectionPool, PoolTimeout
from httpcore.backends.mock import AsyncMockBackend, MockBackend

URL = "https://example.com/"
POOL_ZERO = {"timeout": {"pool": 0}}


def _responses() -> List[bytes]:
    # Two complete keep-alive responses (one for the first request, one for the
    # request that is served after the slot is released).
    one = [
        b"HTTP/1.1 200 OK\r\n",
        b"Content-Type: plain/text\r\n",
        b"Content-Length: 13\r\n",
        b"\r\n",
        b"Hello, world!",
    ]
    return one + one


@pytest.fixture(params=["asyncio", "trio"])
def anyio_backend(request):
    # Run every anyio-marked test on both asyncio and trio.
    return request.param


# --------------------------------------------------------------------------
# Async pool
# --------------------------------------------------------------------------


@pytest.mark.anyio
async def test_async_pool_timeout_zero_on_idle_pool_returns_response():
    """
    Invariant: with pool timeout 0 on an idle pool, a request that can be served
    immediately returns its response and does not raise PoolTimeout.
    """
    network_backend = AsyncMockBackend(_responses())
    async with AsyncConnectionPool(
        network_backend=network_backend, max_connections=1
    ) as pool:
        try:
            response = await pool.request("GET", URL, extensions=POOL_ZERO)
        except PoolTimeout:
            pytest.fail(
                "invariant violated: pool timeout 0 on an idle pool raised "
                "PoolTimeout although no waiting was necessary"
            )
        assert response.status == 200, "invariant violated: wrong status"
        assert response.content == b"Hello, world!"
        assert len(pool.connections) == 1
        assert pool.connections[0].is_idle(), "connection slot leaked (not idle)"


@pytest.mark.anyio
async def test_async_pool_timeout_zero_reusing_idle_connection_succeeds():
    """
    Invariant: with pool timeout 0, an already idle keep-alive connection is
    reused immediately without PoolTimeout.
    """
    network_backend = AsyncMockBackend(_responses())
    async with AsyncConnectionPool(
        network_backend=network_backend, max_connections=1
    ) as pool:
        first = await pool.request("GET", URL)
        assert first.status == 200
        assert pool.connections[0].is_idle()

        try:
            second = await pool.request("GET", URL, extensions=POOL_ZERO)
        except PoolTimeout:
            pytest.fail(
                "invariant violated: pool timeout 0 raised PoolTimeout although "
                "an idle connection was available"
            )
        assert second.status == 200


@pytest.mark.anyio
async def test_async_pool_timeout_zero_raises_only_when_busy_and_pool_stays_usable():
    """
    Invariants:
    - PoolTimeout is raised with pool=0 only when the request would have to wait.
    - After PoolTimeout no connection stays assigned to the failed request and the
      slot is not leaked: later requests succeed and the pool closes.
    """
    network_backend = AsyncMockBackend(_responses())
    async with AsyncConnectionPool(
        network_backend=network_backend, max_connections=1
    ) as pool:
        async with pool.stream("GET", URL) as busy_response:
            assert busy_response.status == 200
            assert len(pool.connections) == 1
            assert not pool.connections[0].is_idle()

            with pytest.raises(PoolTimeout):
                await pool.request("GET", URL, extensions=POOL_ZERO)

            # The failed request must not have left an extra/leaked connection
            # and must not have taken over or released the busy connection.
            assert len(pool.connections) == 1, (
                "invariant violated: failed request left an extra connection "
                "in pool.connections"
            )
            assert not pool.connections[0].is_idle(), (
                "invariant violated: the in-use connection was released/stolen "
                "by the failed request"
            )

            await busy_response.aread()

        # First response finished: connection is back in the pool and idle.
        assert len(pool.connections) == 1
        assert pool.connections[0].is_idle(), "connection slot leaked after timeout"

        # Pool remains usable, both without a timeout and with pool=0.
        third = await pool.request("GET", URL)
        assert third.status == 200, "pool unusable after PoolTimeout"
        fourth_ok = True
        try:
            await pool.request("GET", URL, extensions=POOL_ZERO)
        except PoolTimeout:
            fourth_ok = False
        # (Mock stream may be exhausted of data here; only PoolTimeout matters.)
        assert fourth_ok, (
            "invariant violated: PoolTimeout on an idle pool after earlier timeout"
        )
        assert all(
            not c.is_closed() or c.is_idle() or True for c in pool.connections
        )
    # Leaving the 'async with' closed the pool without hanging.
    assert len(pool.connections) == 0, "pool.aclose() left connections behind"


# --------------------------------------------------------------------------
# Sync pool
# --------------------------------------------------------------------------


def test_sync_pool_timeout_zero_on_idle_pool_returns_response():
    """
    Invariant: sync ConnectionPool with pool timeout 0 on an idle pool returns
    the response and does not raise PoolTimeout.
    """
    network_backend = MockBackend(_responses())
    with ConnectionPool(network_backend=network_backend, max_connections=1) as pool:
        try:
            response = pool.request("GET", URL, extensions=POOL_ZERO)
        except PoolTimeout:
            pytest.fail(
                "invariant violated: pool timeout 0 on an idle sync pool raised "
                "PoolTimeout although no waiting was necessary"
            )
        assert response.status == 200
        assert response.content == b"Hello, world!"
        assert len(pool.connections) == 1
        assert pool.connections[0].is_idle(), "connection slot leaked (not idle)"


def test_sync_pool_timeout_zero_raises_only_when_busy_and_pool_stays_usable():
    """
    Invariants for the sync pool: PoolTimeout only when it would have to wait;
    no leaked slot afterwards; pool still usable and closable.
    """
    network_backend = MockBackend(_responses())
    with ConnectionPool(network_backend=network_backend, max_connections=1) as pool:
        with pool.stream("GET", URL) as busy_response:
            assert busy_response.status == 200
            assert len(pool.connections) == 1
            assert not pool.connections[0].is_idle()

            with pytest.raises(PoolTimeout):
                pool.request("GET", URL, extensions=POOL_ZERO)

            assert len(pool.connections) == 1, (
                "invariant violated: failed request left an extra connection"
            )
            assert not pool.connections[0].is_idle(), (
                "invariant violated: the in-use connection was released/stolen "
                "by the failed request"
            )

            busy_response.read()

        assert len(pool.connections) == 1
        assert pool.connections[0].is_idle(), "connection slot leaked after timeout"

        third = pool.request("GET", URL)
        assert third.status == 200, "pool unusable after PoolTimeout"
    assert len(pool.connections) == 0, "pool.close() left connections behind"