"""Test execution: isolated executors (Docker, local) and a pytest runner with result parsing."""
from asr.execution.base import Executor, ExecResult, make_executor
from asr.execution.pytest_runner import PytestRun, PytestRunner, TestOutcome

__all__ = ["Executor", "ExecResult", "make_executor", "PytestRun", "PytestRunner", "TestOutcome"]
