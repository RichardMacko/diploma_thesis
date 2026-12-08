TASK anyio-4666df3    mode: historical    status: DRAFT    split: development (default split of project anyio)

-- 1. Repository and commit ------------------------------------------------------------------------
  https://github.com/agronholm/anyio.git
  buggy revision (agent works here): 4666df3905af92ac02b515e0827ff9510dcba827
  fix revision (hidden):             19e5477238d37499de42ebedf99c557848479cfb  2025-07-24T09:21:05+02:00
  fix commit message (hidden):       Fixed a cancellation edge case for asyncio CapacityLimiter (#952)

-- 2. Links ----------------------------------------------------------------------------------------
  commit:       https://github.com/agronholm/anyio/commit/19e5477238d37499de42ebedf99c557848479cfb
  pull request: https://github.com/agronholm/anyio/pull/952
  issue:        https://github.com/agronholm/anyio/issues/947   (links are curator-side; the agent never sees them)

-- 3. Bug description shown to the agent (source: changelog) ---------------------------------------
  Title: CapacityLimiter on asyncio: waiting tasks can stay blocked after a cancellation
  An edge case in the asyncio implementation of CapacityLimiter can cause tasks waiting for capacity
  to remain blocked even when capacity should be available.

  The problem occurs under specific cancellation conditions involving tasks waiting to acquire a
  token.

  Investigate the cancellation behavior of CapacityLimiter and create a deterministic test that
  reproduces the issue.

  alternative from issue ([c] to use it): asyncio `CapacityLimiter` lost token on cancellation

  Explanation for the reviewer (hidden from the agent):
    fix changes src/anyio/_backends/_asyncio.py: CapacityLimiter._notify_next_waiter, CapacityLimiter.acquire_on_behalf_of, CapacityLimiter.release_on_behalf_of
    mutation operators applicable to the fix: drop-cancel-checkpoint x2, drop-cleanup-call x2, narrow-base-exception x2, swallow-cancellation x2
    bug-signal:assertion   tests/test_synchronization.py::TestCapacityLimiter::test_acquire_cancelled[asyncio+eager]
      on buggy: Failed: The second borrower failed to acquire the limiter
    bug-signal:assertion   tests/test_synchronization.py::TestCapacityLimiter::test_acquire_cancelled[asyncio+uvloop]
      on buggy: Failed: The second borrower failed to acquire the limiter
    bug-signal:assertion   tests/test_synchronization.py::TestCapacityLimiter::test_acquire_cancelled[asyncio]
      on buggy: Failed: The second borrower failed to acquire the limiter

-- 4. Relevant source files (hints policy: issue) --------------------------------------------------
  hint: src/anyio/_backends/_asyncio.py   <- defines AsyncIOBackend, CancelScope, CapacityLimiter, Event (mentioned in the bug report)
  hint: src/anyio/_backends/_trio.py   <- defines CancelScope, CapacityLimiter, Event (mentioned in the bug report)
  hint: src/anyio/_core/_synchronization.py   <- defines CapacityLimiter, Event (mentioned in the bug report)
  files changed by the fix (hidden): src/anyio/_backends/_asyncio.py
  regression tests: tests/test_synchronization.py   style reference: tests/test_synchronization.py
  (reference tests: test modules named after the hinted source files)

-- 5. Environment and tests ------------------------------------------------------------------------
  environment source: detect
  executor docker · image python:3.12-slim · install pythonpath · pytest -p anyio.pytest_plugin
  oracle verification: verified - 1 hidden test(s) fail on buggy and pass on the fix in all 3 runs, for a bug-related reason
  full run of changed test modules: fixed pass (219 passed) in 33.0s | buggy fail (3 failed, 216 passed) in 33.3s
  fail-to-pass 3 · pass-to-pass 216 · fail on fixed 0 · reruns 3
  hidden test: tests/test_synchronization.py::TestCapacityLimiter::test_acquire_cancelled

-- 6. Uncertainty / missing information ------------------------------------------------------------
  ! bug description derived from a changelog entry (written after the fix; check it describes the symptom)
  ! environment detected at the buggy revision: Python 3.12, install=pythonpath, dependencies as of 2025-08-01

-- 7. Might the description reveal the fix? --------------------------------------------------------
  info  [model] model-based check (claude-sonnet-5-5): no leakage found

  can approve: yes