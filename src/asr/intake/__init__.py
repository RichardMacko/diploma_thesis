"""Task intake: turn a repository into reviewed, runnable research tasks.

Two modes share this package and the same review/approval workflow:

* **historical** (implemented, phase F1): mine fixed interruption-safety bugs from Git history,
  reconstruct the buggy revision (first parent of the fix), transplant the fix's tests to derive
  the hidden oracle, and verify it by real execution.
* **exploratory** (planned, phase F6): scan a revision for suspected interruption-safety problems;
  each finding becomes a hypothesis task without an oracle, confirmed or refuted by the agent's
  generated test. The data model (:class:`asr.intake.models.TaskSource`) and the service API
  already carry the mode so the two paths stay one workflow.

Isolation: this package is on the *curator* side. It reads fix commits and writes ``oracle/`` and
``intake/``. Agent-side modules must never import it (``tests/test_isolation.py``); the agent only
ever sees the approved ``tasks/<id>/task.toml``.

The workflow API for both the terminal and the future web UI is :mod:`asr.intake.service`.
"""
