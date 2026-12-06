from __future__ import annotations

from typing import Any

import pytest

from anyio import CancelScope
from anyio.abc import (
    ByteReceiveStream,
    ByteSendStream,
    Listener,
    ObjectReceiveStream,
    ObjectSendStream,
)
from anyio.lowlevel import checkpoint
from anyio.streams.stapled import (
    MultiListener,
    StapledByteStream,
    StapledObjectStream,
)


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


class CheckpointingObjectSendStream(ObjectSendStream[Any]):
    def __init__(self, error: BaseException | None = None) -> None:
        self.closed = False
        self.close_calls = 0
        self._error = error

    async def send(self, item: Any) -> None:
        raise NotImplementedError

    async def aclose(self) -> None:
        self.close_calls += 1
        self.closed = True
        if self._error is not None:
            raise self._error

        await checkpoint()


class CheckpointingObjectReceiveStream(ObjectReceiveStream[Any]):
    def __init__(self) -> None:
        self.closed = False
        self.close_calls = 0

    async def receive(self) -> Any:
        raise NotImplementedError

    async def aclose(self) -> None:
        self.close_calls += 1
        self.closed = True
        await checkpoint()


class RecordingListener(Listener[Any]):
    def __init__(self) -> None:
        self.closed = False
        self.close_calls = 0

    async def serve(self, handler: Any, task_group: Any = None) -> None:
        raise NotImplementedError

    async def aclose(self) -> None:
        self.close_calls += 1
        self.closed = True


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

    async def test_send_eof_closes_only_send_stream(
        self,
        stapled: StapledByteStream,
        send_stream: CheckpointingByteSendStream,
        receive_stream: CheckpointingByteReceiveStream,
    ) -> None:
        await stapled.send_eof()

        assert send_stream.closed, (
            "resource-released: send_eof() did not close the send stream"
        )
        assert send_stream.close_calls == 1, (
            "state-consistent: send stream should be closed exactly once by send_eof()"
        )
        assert not receive_stream.closed, (
            "state-consistent: send_eof() must not close the receive stream"
        )


class TestStapledObjectStreamInterruption:
    @pytest.fixture
    def send_stream(self) -> CheckpointingObjectSendStream:
        return CheckpointingObjectSendStream()

    @pytest.fixture
    def receive_stream(self) -> CheckpointingObjectReceiveStream:
        return CheckpointingObjectReceiveStream()

    @pytest.fixture
    def stapled(
        self,
        send_stream: CheckpointingObjectSendStream,
        receive_stream: CheckpointingObjectReceiveStream,
    ) -> StapledObjectStream[Any]:
        return StapledObjectStream(send_stream, receive_stream)

    async def test_aclose_without_cancellation_closes_both_streams(
        self,
        stapled: StapledObjectStream[Any],
        send_stream: CheckpointingObjectSendStream,
        receive_stream: CheckpointingObjectReceiveStream,
    ) -> None:
        await stapled.aclose()

        assert send_stream.closed, "resource-released: send stream not closed"
        assert receive_stream.closed, "resource-released: receive stream not closed"
        assert (send_stream.close_calls, receive_stream.close_calls) == (1, 1), (
            "state-consistent: each underlying stream should be closed exactly once"
        )

    async def test_aclose_in_cancelled_scope_closes_both_streams(
        self,
        stapled: StapledObjectStream[Any],
        send_stream: CheckpointingObjectSendStream,
        receive_stream: CheckpointingObjectReceiveStream,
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
        assert send_stream.closed, (
            "resource-released: send stream not closed in a cancelled scope"
        )
        assert receive_stream.closed, (
            "resource-released: receive stream left open when aclose() ran in a "
            "cancelled scope"
        )
        assert (send_stream.close_calls, receive_stream.close_calls) == (1, 1), (
            "state-consistent: each underlying stream should be closed exactly once"
        )

    async def test_aclose_closes_receive_stream_when_send_close_raises(
        self, receive_stream: CheckpointingObjectReceiveStream
    ) -> None:
        class BoomError(Exception):
            pass

        send_stream = CheckpointingObjectSendStream(error=BoomError("boom"))
        stapled = StapledObjectStream(send_stream, receive_stream)

        with pytest.raises(BoomError):
            await stapled.aclose()

        assert send_stream.closed, "resource-released: send stream not closed"
        assert receive_stream.closed, (
            "resource-released: receive stream left open after send_stream.aclose() "
            "raised (original exception must be preserved and cleanup completed)"
        )


class TestMultiListenerClose:
    async def test_aclose_closes_every_listener(self) -> None:
        listeners = [RecordingListener(), RecordingListener(), RecordingListener()]
        multi = MultiListener(listeners)

        await multi.aclose()

        for index, listener in enumerate(listeners):
            assert listener.closed, f"resource-released: listener {index} not closed"
            assert listener.close_calls == 1, (
                f"state-consistent: listener {index} should be closed exactly once"
            )