TASK anyio-a995cdf    mode: historical    status: DRAFT    split: development (default split of project anyio)

-- 1. Repository and commit ------------------------------------------------------------------------
  https://github.com/agronholm/anyio.git
  buggy revision (agent works here): a995cdfe5c16dc95093c890cac35330bac49ae33
  fix revision (hidden):             ecd9b2aa94e69b9683169e2cd51dc3eb844c1478  2026-09-28T04:20:42+08:00
  fix commit message (hidden):       Shield file stream cleanup from cancellation (#1318)

-- 2. Links ----------------------------------------------------------------------------------------
  commit:       https://github.com/agronholm/anyio/commit/ecd9b2aa94e69b9683169e2cd51dc3eb844c1478
  pull request: https://github.com/agronholm/anyio/pull/1318
  issue:        - (no linked issue found)   (links are curator-side; the agent never sees them)

-- 3. Bug description shown to the agent (source: changelog) ---------------------------------------
  Title: `FileReadStream` and `FileWriteStream` leaving files open when cancelled during context manager exit, including unflushed writes
  The project's changelog for the release that addresses this problem describes it as:

  - Fixed `FileReadStream` and `FileWriteStream` leaving files open when cancelled during context
  manager exit, including unflushed writes

  Reproduce the problem described above; the expected behaviour is that it does not occur.

  Explanation for the reviewer (hidden from the agent):
    fix changes src/anyio/streams/file.py: _BaseFileStream.aclose
    mutation operators applicable to the fix: drop-cancel-checkpoint x1, drop-cleanup-call x1, remove-shield x1
    bug-signal:assertion   tests/streams/test_file.py::TestFileReadStream::test_close_on_cancel[asyncio+eager]
      on buggy: AssertionError: assert False
    bug-signal:assertion   tests/streams/test_file.py::TestFileReadStream::test_close_on_cancel[asyncio+uvloop]
      on buggy: AssertionError: assert False
    bug-signal:assertion   tests/streams/test_file.py::TestFileReadStream::test_close_on_cancel[asyncio]
      on buggy: AssertionError: assert False
    bug-signal:assertion   tests/streams/test_file.py::TestFileReadStream::test_close_on_cancel[trio]
      on buggy: AssertionError: assert False
    bug-signal:assertion   tests/streams/test_file.py::TestFileWriteStream::test_close_on_cancel[asyncio+eager]
      on buggy: AssertionError: assert False
    bug-signal:assertion   tests/streams/test_file.py::TestFileWriteStream::test_close_on_cancel[asyncio+uvloop]
      on buggy: AssertionError: assert False
    bug-signal:assertion   tests/streams/test_file.py::TestFileWriteStream::test_close_on_cancel[asyncio]
      on buggy: AssertionError: assert False
    bug-signal:assertion   tests/streams/test_file.py::TestFileWriteStream::test_close_on_cancel[trio]
      on buggy: AssertionError: assert False

-- 4. Relevant source files (hints policy: issue) --------------------------------------------------
  hint: src/anyio/streams/file.py   <- defines FileReadStream, FileWriteStream (mentioned in the bug report)
  files changed by the fix (hidden): src/anyio/streams/file.py
  regression tests: tests/streams/test_file.py   style reference: tests/streams/test_file.py
  (reference tests: test modules named after the hinted source files)

-- 5. Environment and tests ------------------------------------------------------------------------
  environment source: detect
  executor docker · image python:3.13-slim · install pythonpath · pytest -p anyio.pytest_plugin
  oracle verification: verified - 2 hidden test(s) fail on buggy and pass on the fix in all 3 runs, for a bug-related reason
  full run of changed test modules: fixed pass (56 passed) in 12.1s | buggy fail (8 failed, 48 passed) in 13.2s
  fail-to-pass 8 · pass-to-pass 48 · fail on fixed 0 · reruns 3
  hidden test: tests/streams/test_file.py::TestFileReadStream::test_close_on_cancel
  hidden test: tests/streams/test_file.py::TestFileWriteStream::test_close_on_cancel

-- 6. Uncertainty / missing information ------------------------------------------------------------
  ! bug description derived from a changelog entry (written after the fix; check it describes the symptom)
  ! changelog text was redacted automatically: contributor credits removed, reference to the fix PR #1318 removed
  ! environment detected at the buggy revision: Python 3.13, install=pythonpath, dependencies as of 2026-10-01

-- 7. Might the description reveal the fix? --------------------------------------------------------
  info  [source_hints] all hints are files the fix changed (expected if the bug report names them)
  info  [model] model-based check (claude-sonnet-5-5): no leakage found

  can approve: yes