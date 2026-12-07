TASK anyio-c237c32    mode: historical    status: DRAFT    split: development (default split of project anyio)

-- 1. Repository and commit ------------------------------------------------------------------------
  https://github.com/agronholm/anyio.git
  buggy revision (agent works here): c237c32a97d617e528adf5c80942ccbc88248c5f
  fix revision (hidden):             c7b992cdd3a3e692f7f2e67c42917d8063120843  2026-10-11T02:02:37+05:30
  fix commit message (hidden):       Fix connect_tcp() leaking a connected socket on outer cancellation (#1367)

-- 2. Links ----------------------------------------------------------------------------------------
  commit:       https://github.com/agronholm/anyio/commit/c7b992cdd3a3e692f7f2e67c42917d8063120843
  pull request: https://github.com/agronholm/anyio/pull/1367
  issue:        https://github.com/agronholm/anyio/issues/1364   (links are curator-side; the agent never sees them)

-- 3. Bug description shown to the agent (source: issue) -------------------------------------------
  Title: connect_tcp() leaks a connected socket when an enclosing scope is cancelled after the connect succeeds
  connect_tcp() leaks a connected socket when an enclosing scope is cancelled

  AnyIO version

  4.15.1 (also 4.14.2)

  Python version

  3.12.12

  What happened?

  anyio.connect_tcp() can leave a successfully established TCP connection open when an enclosing
  cancellation scope expires during the connection operation.

  The caller receives a TimeoutError or cancellation exception, but the remote peer may continue to
  observe an open connection that is never used and never closed.

  This can cause resource leaks and may prevent an asyncio server from completing its shutdown.

  The issue has been observed in applications using httpx/httpcore, particularly under CPU
  starvation, where connection completion and the caller's timeout can become ready during the same
  event-loop iteration.

  How can we reproduce the bug?

  The following example widens the timing window deterministically. The backend connection succeeds
  and then blocks the event loop beyond the caller's deadline:

  import asyncio
  import time

  import anyio
  from anyio._core import _sockets


  async def main() -> None:
      open_server_side = 0

      async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
          nonlocal open_server_side
          open_server_side += 1
          await reader.read()
          open_server_side -= 1
          writer.close()

      server = await asyncio.start_server(serve, "127.0.0.1", 0)
      port = server.sockets[0].getsockname()[1]

      backend = _sockets.get_async_backend()
      real = backend.connect_tcp

      async def connect_then_stall(*args, **kwargs):
          stream = await real(*args, **kwargs)
          time.sleep(0.3)
          return stream

      backend.connect_tcp = connect_then_stall
      try:
          with anyio.fail_after(0.1):
              await anyio.connect_tcp("127.0.0.1", port)
      except TimeoutError:
          print("connect_tcp raised TimeoutError")
      finally:
          backend.connect_tcp = real

      await anyio.sleep(1)
      print("server-side connections still open:", open_server_side)

      server.close()
      try:
          await asyncio.wait_for(server.wait_closed(), 2)
      except TimeoutError:
          print("server.wait_closed() hangs on the orphaned connection")


  asyncio.run(main())

  Expected behavior on the affected versions:

  connect_tcp raised TimeoutError
  server-side connections still open: 1
  server.wait_closed() hangs on the orphaned connection

  alternative from changelog ([c] to use it): `connect_tcp()` leaking a connected socket when an enclosing cancel scope was cancelled be

  Explanation for the reviewer (hidden from the agent):
    fix changes src/anyio/_core/_sockets.py: connect_tcp
    mutation operators applicable to the fix: delete-finally-body x1, drop-cleanup-call x2, narrow-base-exception x2, swallow-cancellation x2
    bug-signal:assertion   tests/test_sockets.py::TestTCPStream::test_connect_tcp_closes_winner_on_outer_cancellation[asyncio+eager-ipv4]
      on buggy: Failed: DID NOT RAISE ClosedResourceError
    bug-signal:assertion   tests/test_sockets.py::TestTCPStream::test_connect_tcp_closes_winner_on_outer_cancellation[asyncio+eager-ipv6]
      on buggy: Failed: DID NOT RAISE ClosedResourceError
    bug-signal:exception   tests/test_sockets.py::TestTCPStream::test_connect_tcp_closes_winner_on_outer_cancellation[asyncio+uvloop-ipv4]
      on buggy: failed on teardown with "pytest.PytestUnraisableExceptionWarning: Exception ignored in: 'uvloop.loop.__uv_walk
    bug-signal:exception   tests/test_sockets.py::TestTCPStream::test_connect_tcp_closes_winner_on_outer_cancellation[asyncio+uvloop-ipv6]
      on buggy: failed on teardown with "pytest.PytestUnraisableExceptionWarning: Exception ignored while finalizing coroutine
    bug-signal:assertion   tests/test_sockets.py::TestTCPStream::test_connect_tcp_closes_winner_on_outer_cancellation[asyncio-ipv4]
      on buggy: Failed: DID NOT RAISE ClosedResourceError
    bug-signal:assertion   tests/test_sockets.py::TestTCPStream::test_connect_tcp_closes_winner_on_outer_cancellation[asyncio-ipv6]
      on buggy: Failed: DID NOT RAISE ClosedResourceError
    bug-signal:assertion   tests/test_sockets.py::TestTCPStream::test_connect_tcp_closes_winner_on_outer_cancellation[trio-ipv4]
      on buggy: Failed: DID NOT RAISE ClosedResourceError
    bug-signal:assertion   tests/test_sockets.py::TestTCPStream::test_connect_tcp_closes_winner_on_outer_cancellation[trio-ipv6]
      on buggy: Failed: DID NOT RAISE ClosedResourceError
    ... 2 more fail-to-pass node(s)

-- 4. Relevant source files (hints policy: issue) --------------------------------------------------
  hint: src/anyio/_core/_eventloop.py   <- defines get_async_backend (mentioned in the bug report)
  hint: src/anyio/_core/_sockets.py   <- defines connect_tcp (mentioned in the bug report)
  hint: src/anyio/_core/_tasks.py   <- defines fail_after (mentioned in the bug report)
  files changed by the fix (hidden): src/anyio/_core/_sockets.py
  regression tests: tests/test_eventloop.py, tests/test_sockets.py   style reference: tests/test_eventloop.py
  (reference tests: test modules named after the hinted source files)

-- 5. Environment and tests ------------------------------------------------------------------------
  environment source: detect
  executor docker · image python:3.14-slim · install pythonpath · pytest -p anyio.pytest_plugin
  oracle verification: verified - 2 hidden test(s) fail on buggy and pass on the fix in all 3 runs, for a bug-related reason
  full run of changed test modules: fixed fail (208 failed, 1141 passed) in 215.3s | buggy fail (2 error, 218 failed, 1131 passed) in 221.2s
  fail-to-pass 10 · pass-to-pass 1131 · fail on fixed 208 · reruns 3
  hidden test: tests/test_sockets.py::TestTCPStream::test_connect_tcp_closes_winner_on_outer_cancellation
  hidden test: tests/test_sockets.py::TestTCPStream::test_unretrieved_future_exception_server_crash

-- 6. Uncertainty / missing information ------------------------------------------------------------
  ! environment detected at the buggy revision: Python 3.14, install=pythonpath, dependencies as of 2026-11-01

-- 7. Might the description reveal the fix? --------------------------------------------------------
  info  [model] model-based check (claude-sonnet-5-5): no leakage found

  can approve: yes