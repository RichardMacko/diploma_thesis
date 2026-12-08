TASK anyio-6f122ab    mode: historical    status: DRAFT    split: development (default split of project anyio)

-- 1. Repository and commit ------------------------------------------------------------------------
  https://github.com/agronholm/anyio.git
  buggy revision (agent works here): 6f122abdc6f6b166c6b6ac27d36d55cdf8fa08e8
  fix revision (hidden):             9369d80b9e8292f2a892a9d5c73923c6a28aa08c  2026-03-24T14:10:16+02:00
  fix commit message (hidden):       Fixed Condition.wait() not handing over notification when cancelled

-- 2. Links ----------------------------------------------------------------------------------------
  commit:       https://github.com/agronholm/anyio/commit/9369d80b9e8292f2a892a9d5c73923c6a28aa08c
  pull request: -
  issue:        - (no linked issue found)   (links are curator-side; the agent never sees them)

-- 3. Bug description shown to the agent (source: changelog) ---------------------------------------
  Title: Condition: a waiter cancelled during notify() can leave other waiters blocked
  When a task waiting in Condition.wait() is cancelled at about the same time as notify() is called,
  other tasks waiting on the same condition may stay blocked although a notification was sent.

  Investigate the cancellation behaviour of Condition.wait() and create a deterministic test that
  reproduces the issue.

  Explanation for the reviewer (hidden from the agent):
    fix changes src/anyio/_core/_synchronization.py: Condition.wait
    mutation operators applicable to the fix: delete-finally-body x1, drop-cancel-checkpoint x1, drop-cleanup-call x2, narrow-base-exception x1, remove-shield x1, swallow-cancellation x1
    bug-signal:exception   tests/test_synchronization.py::TestCondition::test_notification_handover_on_cancel[asyncio+eager]
      on buggy: TimeoutError() [single exception in ExceptionGroup]
    bug-signal:exception   tests/test_synchronization.py::TestCondition::test_notification_handover_on_cancel[asyncio+uvloop]
      on buggy: TimeoutError() [single exception in ExceptionGroup]
    bug-signal:exception   tests/test_synchronization.py::TestCondition::test_notification_handover_on_cancel[asyncio]
      on buggy: TimeoutError() [single exception in ExceptionGroup]
    flaky                  tests/test_synchronization.py::TestCondition::test_notification_handover_on_cancel[trio]
      on buggy: TimeoutError() [single exception in ExceptionGroup]

-- 4. Relevant source files (hints policy: issue) --------------------------------------------------
  hint: src/anyio/_core/_synchronization.py   <- defines Condition (mentioned in the bug report)
  files changed by the fix (hidden): src/anyio/_core/_synchronization.py
  regression tests: tests/test_synchronization.py   style reference: tests/test_synchronization.py
  (reference tests: test modules named after the hinted source files)

-- 5. Environment and tests ------------------------------------------------------------------------
  environment source: detect
  executor docker · image python:3.13-slim · install pythonpath · pytest -p anyio.pytest_plugin
  oracle verification: verified - 1 hidden test(s) fail on buggy and pass on the fix in all 3 runs, for a bug-related reason
  full run of changed test modules: fixed pass (235 passed) in 32.3s | buggy fail (4 failed, 231 passed) in 43.7s
  fail-to-pass 4 · pass-to-pass 231 · fail on fixed 0 · reruns 3
  hidden test: tests/test_synchronization.py::TestCondition::test_notification_handover_on_cancel

-- 6. Uncertainty / missing information ------------------------------------------------------------
  ! bug description derived from a changelog entry (written after the fix; check it describes the symptom)
  ! environment detected at the buggy revision: Python 3.13, install=pythonpath, dependencies as of 2026-04-01

-- 7. Might the description reveal the fix? --------------------------------------------------------
  info  [source_hints] all hints are files the fix changed (expected if the bug report names them)
  info  [model] model-based check (claude-sonnet-5-5): no leakage found

  can approve: yes