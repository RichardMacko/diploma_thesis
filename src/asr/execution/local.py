"""Local executor (no container). Used for framework self-tests and toy repositories."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from asr.execution.base import ExecResult, Executor
from asr.util import _SECRET_NAME


class LocalExecutor(Executor):
    name = "local"
    _workdir: Path | None = None

    @property
    def work_path(self) -> str:
        return str(self._workdir) if self._workdir else "."

    def out_path(self, out_dir: Path) -> str:
        return str(out_dir.resolve())

    def prepare(self, log=None) -> dict[str, Any]:
        if self.env.install != "pythonpath":
            raise ValueError(f"install mode {self.env.install!r} needs the docker executor")
        return {"executor": "local", "python": self._python()}

    def _python(self) -> str:
        return sys.executable if self.env.python in ("python", "", None) else self.env.python

    def run(self, workdir: Path, argv: list[str], out_dir: Path, timeout: float) -> ExecResult:
        out_dir.mkdir(parents=True, exist_ok=True)
        self._workdir = workdir.resolve()
        argv = [self._python() if a == "python" and i == 0 else a for i, a in enumerate(argv)]
        # do not leak secrets into the code under test
        env = {k: v for k, v in os.environ.items() if not _SECRET_NAME.search(k)}
        env.update(self.expand_env(workdir))
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        t0 = time.monotonic()
        try:
            proc = subprocess.run(argv, cwd=workdir, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=timeout, env=env)
            return ExecResult(proc.returncode, proc.stdout, proc.stderr, round(time.monotonic() - t0, 2),
                              command=argv)
        except subprocess.TimeoutExpired as exc:
            out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            return ExecResult(-1, out, "timeout", round(time.monotonic() - t0, 2), timed_out=True, command=argv)
