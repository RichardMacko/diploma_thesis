TASK anyio-d517ee1    mode: historical    status: DRAFT    split: development (default split of project anyio)

-- 1. Repository and commit ------------------------------------------------------------------------
  https://github.com/agronholm/anyio.git
  buggy revision (agent works here): d517ee1d41080073cc244d8adebf822a08b762de
  fix revision (hidden):             f8b9f011e548c2c1c3e9abb0287bb1048ab3dca8  2026-06-15T14:53:43-07:00
  fix commit message (hidden):       Fixed asyncio lock waiter deadlocks after cancellation (#1145)

-- 2. Links ----------------------------------------------------------------------------------------
  commit:       https://github.com/agronholm/anyio/commit/f8b9f011e548c2c1c3e9abb0287bb1048ab3dca8
  pull request: https://github.com/agronholm/anyio/pull/1145
  issue:        - (no linked issue found)   (links are curator-side; the agent never sees them)

-- 3. Bug description shown to the agent (source: manual) ------------------------------------------
  Title: Cancelled waiters can leave anyio Lock and Semaphore in an inconsistent state on asyncio
  On the asyncio backend, cancelling tasks that are waiting in `Lock.acquire()` or
  `Semaphore.acquire()`
  while the primitive is contended can leave the primitive in an inconsistent state.

  Observed: after such a cancellation, `lock.statistics().tasks_waiting` (or
  `semaphore.statistics().tasks_waiting`) still reports a waiting task although no task is waiting
  any more, and in real applications later `acquire()` calls can block forever.

  Expected: a cancelled waiter must not affect the primitive. Once it has been cancelled it is no
  longer counted as waiting, and other tasks can acquire the lock / semaphore as usual. The trio
  backend behaves correctly.

  alternative from changelog ([c] to use it): Asyncio `Lock` and `Semaphore` deadlocks caused by cancelled waiters left queued during re

  Explanation for the reviewer (hidden from the agent):
    fix changes src/anyio/_backends/_asyncio.py: Lock.acquire, Lock.release, Semaphore.acquire, Semaphore.release
    mutation operators applicable to the fix: drop-cancel-checkpoint x4, drop-cleanup-call x6, swallow-cancellation x4
    bug-signal:assertion   tests/test_synchronization.py::TestLock::test_cancelled_after_acquire[asyncio+eager]
      on buggy: AssertionError('assert 1 == 0\n +  where 1 = LockStatistics(locked=False, owner=None, tasks_waiting=1).tasks_w
    bug-signal:assertion   tests/test_synchronization.py::TestLock::test_cancelled_after_acquire[asyncio+uvloop]
      on buggy: AssertionError('assert 1 == 0\n +  where 1 = LockStatistics(locked=False, owner=None, tasks_waiting=1).tasks_w
    bug-signal:assertion   tests/test_synchronization.py::TestLock::test_cancelled_after_acquire[asyncio]
      on buggy: AssertionError('assert 1 == 0\n +  where 1 = LockStatistics(locked=False, owner=None, tasks_waiting=1).tasks_w
    bug-signal:assertion   tests/test_synchronization.py::TestSemaphore::test_cancelled_after_acquire[asyncio+eager]
      on buggy: AssertionError('assert 1 == 0\n +  where 1 = SemaphoreStatistics(tasks_waiting=1).tasks_waiting\n +    where S
    bug-signal:assertion   tests/test_synchronization.py::TestSemaphore::test_cancelled_after_acquire[asyncio+uvloop]
      on buggy: AssertionError('assert 1 == 0\n +  where 1 = SemaphoreStatistics(tasks_waiting=1).tasks_waiting\n +    where S
    bug-signal:assertion   tests/test_synchronization.py::TestSemaphore::test_cancelled_after_acquire[asyncio]
      on buggy: AssertionError('assert 1 == 0\n +  where 1 = SemaphoreStatistics(tasks_waiting=1).tasks_waiting\n +    where S

-- 4. Relevant source files (hints policy: issue) --------------------------------------------------
  hint: src/anyio/_backends/_asyncio.py   <- defines Lock, Semaphore (mentioned in the bug report)
  hint: src/anyio/_backends/_trio.py   <- defines Lock, Semaphore (mentioned in the bug report)
  hint: src/anyio/_core/_synchronization.py   <- defines Lock, Semaphore (mentioned in the bug report)
  files changed by the fix (hidden): src/anyio/_backends/_asyncio.py
  regression tests: tests/test_synchronization.py   style reference: tests/test_synchronization.py
  (reference tests: test modules named after the hinted source files)

-- 5. Environment and tests ------------------------------------------------------------------------
  environment source: detect
  executor docker · image python:3.13-slim · install pythonpath · pytest -p anyio.pytest_plugin
  oracle verification: verified - 2 hidden test(s) fail on buggy and pass on the fix in all 3 runs, for a bug-related reason
  full run of changed test modules: fixed pass (243 passed) in 42.4s | buggy fail (6 failed, 237 passed) in 43.1s
  fail-to-pass 6 · pass-to-pass 237 · fail on fixed 0 · reruns 3
  hidden test: tests/test_synchronization.py::TestLock::test_cancelled_after_acquire
  hidden test: tests/test_synchronization.py::TestSemaphore::test_cancelled_after_acquire

-- 6. Uncertainty / missing information ------------------------------------------------------------
  ! bug description was written by hand
  ! environment detected at the buggy revision: Python 3.13, install=pythonpath, dependencies as of 2026-07-01

-- 7. Might the description reveal the fix? --------------------------------------------------------
  info  [model] model-based check (claude-sonnet-5-5): no leakage found

  can approve: yes