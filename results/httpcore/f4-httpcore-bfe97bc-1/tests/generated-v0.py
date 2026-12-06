"""
Regression tests: a pool timeout of 0 must not raise PoolTimeout when a
connection can be served immediately (sync ConnectionPool and AsyncConnectionPool,
asyncio and trio backends).

Interruption strategy: timeout-expiry. The zero pool deadline is the
deterministic interruption, with no sleeps and no wall-clock timing.
"""
from typing import List

import pytest

from httpcore import AsyncConnectionPool, ConnectionPool, PoolTimeout
from httpcore.backends.mock import AsyncMockBackend, MockBackend

URL = "https://example.com/"
ZERO_POOL = {"timeout": {"pool": 0}}


def _responses(n: int = 4) -> List[bytes]:
    buffer: List[bytes] = []
    for _ in range(n):
        buffer += [
            b"HTTP/1.1 200 OK\r\n",
            b"Content-Type: plain/text\r\n",
            b"Content-Length: 13\r\n",
            b"\r\n",
            b"Hello, world!",
        ]
    return buffer


def _queue_len(pool):
    # No public observation of the request queue exists, so the private
    # `_requests` attribute is inspected. Returns None if it is not present.
    requests = getattr(pool, "_requests", None)
    return None if requests is None else len(requests)


@pytest.fixture(params=["asyncio", "trio"])
def anyio_backend(request):
    # Run every async test on both backends.
    return request.param


# --------------------------------------------------------------------------
# Async pool
# --------------------------------------------------------------------------


@pytest.mark.anyio
async def test_async_pool_timeout_zero_on_idle_pool_succeeds():
    network_backend = AsyncMockBackend(_responses())
    async with AsyncConnectionPool(
        network_backend=network_backend, max_connections=1
    ) as pool:
        try:
            response = await pool.request("GET", URL, extensions=ZERO_POOL)
        except PoolTimeout:
            pytest.fail(
                "invariant violated: pool timeout 0 raised PoolTimeout "
                "although the idle pool could serve the request immediately"
            )
        assert response.status == 200, "request with pool=0 did not return response"
        assert response.content == b"Hello, world!", "unexpected body"
        assert len(pool.connections) == 1, "pool should hold exactly one connection"


@pytest.mark.anyio
@pytest.mark.parametrize("pool_timeout", [None, 5.0])
async def test_async_pool_timeout_none_or_positive_on_idle_pool_succeeds(pool_timeout):
    network_backend = AsyncMockBackend(_responses())
    async with AsyncConnectionPool(
        network_backend=network_backend, max_connections=1
    ) as pool:
        response = await pool.request(
            "GET", URL, extensions={"timeout": {"pool": pool_timeout}}
        )
        assert response.status == 200, "None/positive pool timeout behaviour changed"
        assert len(pool.connections) == 1, "pool should hold exactly one connection"


@pytest.mark.anyio
async def test_async_pool_timeout_zero_raises_only_when_connection_busy():
    network_backend = AsyncMockBackend(_responses())
    async with AsyncConnectionPool(
        network_backend=network_backend, max_connections=1
    ) as pool:
        async with pool.stream("GET", URL) as first:
            assert first.status == 200
            # Body unread: the single connection is held by an open response.
            queue_before = _queue_len(pool)
            for _ in range(3):
                with pytest.raises(PoolTimeout):
                    await pool.request("GET", URL, extensions=ZERO_POOL)
                assert len(pool.connections) == 1, (
                    "invariant violated: failed pool=0 request grew pool.connections "
                    "or exceeded max_connections"
                )
                assert _queue_len(pool) == queue_before, (
                    "invariant violated: failed request left in the pool request queue"
                )


@pytest.mark.anyio
async def test_async_pool_usable_after_pool_timeout():
    network_backend = AsyncMockBackend(_responses())
    async with AsyncConnectionPool(
        network_backend=network_backend, max_connections=1
    ) as pool:
        async with pool.stream("GET", URL) as first:
            assert first.status == 200
            with pytest.raises(PoolTimeout):
                await pool.request("GET", URL, extensions=ZERO_POOL)

        # First response closed: the failed request must not occupy a slot.
        response = await pool.request("GET", URL)
        assert response.status == 200, "pool unusable after PoolTimeout (no timeout)"

        response = await pool.request(
            "GET", URL, extensions={"timeout": {"pool": 5.0}}
        )
        assert response.status == 200, "pool unusable after PoolTimeout (generous)"
        assert len(pool.connections) <= 1, "max_connections exceeded"
        assert _queue_len(pool) in (None, 0), "request queue not empty when idle"


# --------------------------------------------------------------------------
# Sync pool
# --------------------------------------------------------------------------


def test_sync_pool_timeout_zero_on_idle_pool_succeeds():
    network_backend = MockBackend(_responses())
    with ConnectionPool(network_backend=network_backend, max_connections=1) as pool:
        try:
            response = pool.request("GET", URL, extensions=ZERO_POOL)
        except PoolTimeout:
            pytest.fail(
                "invariant violated: pool timeout 0 raised PoolTimeout "
                "although the idle pool could serve the request immediately"
            )
        assert response.status == 200, "request with pool=0 did not return response"
        assert response.content == b"Hello, world!", "unexpected body"
        assert len(pool.connections) == 1, "pool should hold exactly one connection"


@pytest.mark.parametrize("pool_timeout", [None, 5.0])
def test_sync_pool_timeout_none_or_positive_on_idle_pool_succeeds(pool_timeout):
    network_backend = MockBackend(_responses())
    with ConnectionPool(network_backend=network_backend, max_connections=1) as pool:
        response = pool.request(
            "GET", URL, extensions={"timeout": {"pool": pool_timeout}}
        )
        assert response.status == 200, "None/positive pool timeout behaviour changed"
        assert len(pool.connections) == 1, "pool should hold exactly one connection"


def test_sync_pool_timeout_zero_raises_only_when_connection_busy():
    network_backend = MockBackend(_responses())
    with ConnectionPool(network_backend=network_backend, max_connections=1) as pool:
        with pool.stream("GET", URL) as first:
            assert first.status == 200
            queue_before = _queue_len(pool)
            for _ in range(3):
                with pytest.raises(PoolTimeout):
                    pool.request("GET", URL, extensions=ZERO_POOL)
                assert len(pool.connections) == 1, (
                    "invariant violated: failed pool=0 request grew pool.connections "
                    "or exceeded max_connections"
                )
                assert _queue_len(pool) == queue_before, (
                    "invariant violated: failed request left in the pool request queue"
                )


def test_sync_pool_usable_after_pool_timeout():
    network_backend = MockBackend(_responses())
    with ConnectionPool(network_backend=network_backend, max_connections=1) as pool:
        with pool.stream("GET", URL) as first:
            assert first.status == 200
            with pytest.raises(PoolTimeout):
                pool.request("GET", URL, extensions=ZERO_POOL)

        response = pool.request("GET", URL)
        assert response.status == 200, "pool unusable after PoolTimeout (no timeout)"

        response = pool.request("GET", URL, extensions={"timeout": {"pool": 5.0}})
        assert response.status == 200, "pool unusable after PoolTimeout (generous)"
        assert len(pool.connections) <= 1, "max_connections exceeded"
        assert _queue_len(pool) in (None, 0), "request queue not empty when idle"