from __future__ import annotations

import pytest

from anyio import CancelScope
from anyio.abc import ByteReceiveStream, ByteSendStream
from anyio.lowlevel import checkpoint
from anyio.streams.stapled import StapledByteStream


class CheckpointingByteSendStream(ByteSendStream):
    """Marks itself closed, then hits a checkpoint (like a stream whose aclose() yields)."""

    def __init__(self, error: BaseException | None = None) -> None:
        self.closed = False
        self.close_calls = 0
        self._error = error

    async def send(self, item: bytes) -> None:
        raise NotImplementedError

    async def aclose(self) -> None:
        self.close_calls += 1
        self.closed = True
        if self._error is not None:
            raise self._error

        await checkpoint()


class CheckpointingByteReceiveStream(ByteReceiveStream):
    def __init__(self) -> None:
        self.closed = False
        self.close_calls = 0

    async def receive(self, max_bytes: int = 65536) -> bytes:
        raise NotImplementedError

    async def aclose(self) -> None:
        self.close_calls += 1
        self.closed = True
        await checkpoint()


class TestStapledByteStreamInterruption:
    @pytest.fixture
    def send_stream(self) -> CheckpointingByteSendStream:
        return CheckpointingByteSendStream()

    @pytest.fixture
    def receive_stream(self) -> CheckpointingByteReceiveStream:
        return CheckpointingByteReceiveStream()

    @pytest.fixture
    def stapled(
        self,
        send_stream: CheckpointingByteSendStream,
        receive_stream: CheckpointingByteReceiveStream,
    ) -> StapledByteStream:
        return StapledByteStream(send_stream, receive_stream)

    async def test_aclose_without_cancellation_closes_both_streams(
        self,
        stapled: StapledByteStream,
        send_stream: CheckpointingByteSendStream,
        receive_stream: CheckpointingByteReceiveStream,
    ) -> None:
        # Control: no interruption at all
        await stapled.aclose()
        assert send_stream.closed, "resource-released: send stream not closed"
        assert receive_stream.closed, "resource-released: receive stream not closed"

    async def test_aclose_in_cancelled_scope_closes_both_streams(
        self,
        stapled: StapledByteStream,
        send_stream: CheckpointingByteSendStream,
        receive_stream: CheckpointingByteReceiveStream,
    ) -> None:
        with CancelScope() as scope:
            scope.cancel()
            await stapled.aclose()
            # If aclose() itself swallowed/shielded the cancellation, the next
            # checkpoint must still deliver it.
            await checkpoint()

        assert send_stream.closed, (
            "resource-released: send stream was not closed by aclose() in a "
            "cancelled scope"
        )
        assert receive_stream.closed, (
            "resource-released: cleanup abandoned after the first stream; "
            "receive stream left open when aclose() ran in a cancelled scope"
        )

    async def test_aclose_in_cancelled_scope_still_propagates_cancellation(
        self,
        stapled: StapledByteStream,
        receive_stream: CheckpointingByteReceiveStream,
    ) -> None:
        with CancelScope() as scope:
            scope.cancel()
            await stapled.aclose()
            await checkpoint()
            pytest.fail(
                "cancellation-propagated: cancellation was swallowed; code after "
                "aclose() and a checkpoint ran inside a cancelled scope"
            )

        assert scope.cancelled_caught, (
            "cancellation-propagated: cancel scope did not report the cancellation"
        )
        assert receive_stream.closed, (
            "state-consistent: cancellation delivered but receive stream left open"
        )

    async def test_aclose_cancellation_closes_each_stream_exactly_once(
        self,
        stapled: StapledByteStream,
        send_stream: CheckpointingByteSendStream,
        receive_stream: CheckpointingByteReceiveStream,
    ) -> None:
        with CancelScope() as scope:
            scope.cancel()
            await stapled.aclose()
            await checkpoint()

        assert scope.cancelled_caught, (
            "cancellation-propagated: cancel scope did not report the cancellation"
        )
        assert (send_stream.close_calls, receive_stream.close_calls) == (1, 1), (
            "state-consistent: each underlying stream should be closed exactly once"
        )

    async def test_aclose_closes_receive_stream_when_send_close_raises(
        self, receive_stream: CheckpointingByteReceiveStream
    ) -> None:
        class BoomError(Exception):
            pass

        send_stream = CheckpointingByteSendStream(error=BoomError("boom"))
        stapled = StapledByteStream(send_stream, receive_stream)

        with pytest.raises(BoomError):
            await stapled.aclose()

        assert send_stream.closed, "resource-released: send stream not closed"
        assert receive_stream.closed, (
            "resource-released: receive stream left open after send_stream.aclose() "
            "raised (original exception must be preserved and cleanup completed)"
        )