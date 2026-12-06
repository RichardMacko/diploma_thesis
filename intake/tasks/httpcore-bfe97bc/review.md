TASK httpcore-bfe97bc    mode: historical    status: DRAFT    split: heldout (default split of project httpcore)

-- 1. Repository and commit ------------------------------------------------------------------------
  https://github.com/encode/httpcore.git
  buggy revision (agent works here): bfe97bcb9fe7c6a71af9ea4f81928426bd4e8485
  fix revision (hidden):             c353ce297502b4c87dab0a59e0d3d2be261574d7  2023-05-17T16:11:08+01:00
  fix commit message (hidden):       Fix pool timeout edge-case. (#688)

-- 2. Links ----------------------------------------------------------------------------------------
  commit:       https://github.com/encode/httpcore/commit/c353ce297502b4c87dab0a59e0d3d2be261574d7
  pull request: https://github.com/encode/httpcore/pull/688
  issue:        - (no linked issue found)   (links are curator-side; the agent never sees them)

-- 3. Bug description shown to the agent (source: manual) ------------------------------------------
  Title: A pool timeout of 0 raises PoolTimeout even when a connection is immediately available
  Setting the pool timeout to zero, e.g. `extensions={"timeout": {"pool": 0}}`, is meant to say
  "do not wait for a connection". However, requests fail with `httpcore.PoolTimeout` even when the
  pool does not have to wait at all.

  Example: an `AsyncConnectionPool(max_connections=1)` (or the sync `ConnectionPool`) that is idle.
  Sending a request with a pool timeout of 0 raises `PoolTimeout` instead of returning the response.

  Expected: a pool timeout of 0 only raises `PoolTimeout` if the request would actually have to wait
  for a connection. Requests that can be served right away succeed.

  alternative from model ([c] to use it): PoolTimeout raised even though a connection was already assigned to the request when the p

  Explanation for the reviewer (hidden from the agent):
    fix changes httpcore/_async/connection_pool.py: RequestStatus.wait_for_connection
    fix changes httpcore/_sync/connection_pool.py: RequestStatus.wait_for_connection
    bug-signal:exception   tests/_async/test_connection_pool.py::test_connection_pool_timeout_zero[asyncio]
      on buggy: httpcore.PoolTimeout
    bug-signal:exception   tests/_async/test_connection_pool.py::test_connection_pool_timeout_zero[trio]
      on buggy: httpcore.PoolTimeout

-- 4. Relevant source files (hints policy: issue) --------------------------------------------------
  hint: httpcore/_exceptions.py   <- defines PoolTimeout (mentioned in the bug report)
  hint: httpcore/_sync/connection_pool.py   <- defines ConnectionPool (mentioned in the bug report)
  files changed by the fix (hidden): httpcore/_async/connection_pool.py, httpcore/_sync/connection_pool.py
  regression tests: tests/_async/test_connection_pool.py, tests/_sync/test_connection_pool.py   style reference: tests/_async/test_connection_pool.py
  (reference tests: test modules named after the hinted source files)

-- 5. Environment and tests ------------------------------------------------------------------------
  environment source: detect
  executor docker · image python:3.10-slim · install pythonpath · pytest 
  oracle verification: verified - 1 hidden test(s) fail on buggy and pass on the fix in all 3 runs, for a bug-related reason
  full run of changed test modules: fixed pass (45 passed) in 5.3s | buggy fail (2 failed, 43 passed) in 4.7s
  fail-to-pass 2 · pass-to-pass 43 · fail on fixed 0 · reruns 3
  hidden test: tests/_async/test_connection_pool.py::test_connection_pool_timeout_zero

-- 6. Uncertainty / missing information ------------------------------------------------------------
  ! bug description was written by hand
  ! environment detected at the buggy revision: Python 3.10, install=pythonpath, dependencies as of 2023-06-01
  ! our mutation operators create no mutant in the functions the fix changed

-- 7. Might the description reveal the fix? --------------------------------------------------------
  info  [model] model-based check (claude-sonnet-5-5): no leakage found

  can approve: yes