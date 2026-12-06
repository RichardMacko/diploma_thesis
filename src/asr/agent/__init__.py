"""Agent-facing stages. RULE: nothing in this package may import :mod:`asr.evaluation` or read
the oracle directory; the agent sees only the task's agent view and its own sandbox.
(Enforced by tests/test_isolation.py.)"""
