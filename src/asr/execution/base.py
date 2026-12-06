from __future__ import annotations

import abc
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from asr.config import Environment


@dataclass
class ExecResult:
    returncode: int
    stdout: str
    stderr: str
    seconds: float
    timed_out: bool = False
    command: list[str] = field(default_factory=list)


class Executor(abc.ABC):
    """Runs a command with the code of a sandbox mounted at :pyattr:`work_path`."""

    name = "abstract"

    def __init__(self, env: Environment):
        self.env = env

    @property
    @abc.abstractmethod
    def work_path(self) -> str: ...

    @abc.abstractmethod
    def out_path(self, out_dir: Path) -> str: ...

    def prepare(self, log=None) -> dict[str, Any]:
        """Build/verify the environment. Returns a description for the run record."""
        return {"executor": self.name}

    @abc.abstractmethod
    def run(self, workdir: Path, argv: list[str], out_dir: Path, timeout: float) -> ExecResult: ...

    def expand_env(self, workdir: Path) -> dict[str, str]:
        return {k: v.replace("{work}", self.work_path) for k, v in self.env.env.items()}


def make_executor(env: Environment) -> Executor:
    if env.executor == "docker":
        from asr.execution.docker import DockerExecutor
        return DockerExecutor(env)
    if env.executor == "local":
        from asr.execution.local import LocalExecutor
        return LocalExecutor(env)
    raise ValueError(f"unknown executor {env.executor!r}")
