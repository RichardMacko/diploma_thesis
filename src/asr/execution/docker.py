"""Docker executor: one image per environment spec (content-addressed tag), one container per run."""
from __future__ import annotations

import json
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from asr.execution.base import ExecResult, Executor
from asr.util import short_hash


class DockerExecutor(Executor):
    name = "docker"

    @property
    def image(self) -> str:
        return f"asr-env:{short_hash(self.env.spec())}"

    @property
    def work_path(self) -> str:
        return "/work"

    def out_path(self, out_dir: Path) -> str:
        return "/out"

    def dockerfile(self) -> str:
        lines = [f"FROM {self.env.base_image}"]
        if self.env.pip:
            lines.append("RUN " + json.dumps(["pip", "install", "--no-cache-dir", *self.env.pip]))
        lines += ["ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1", "WORKDIR /work"]
        return "\n".join(lines) + "\n"

    def prepare(self, log=None) -> dict[str, Any]:
        inspect = subprocess.run(["docker", "image", "inspect", self.image, "--format", "{{.Id}}"],
                                 capture_output=True, text=True)
        built = False
        if inspect.returncode != 0:
            if log:
                log(f"building Docker image {self.image} (first use of this environment)")
            proc = subprocess.run(["docker", "build", "-q", "-t", self.image, "-"], input=self.dockerfile(),
                                  capture_output=True, text=True, encoding="utf-8", errors="replace")
            if proc.returncode != 0:
                raise RuntimeError(f"docker build failed:\n{proc.stderr[-3000:]}")
            built = True
            inspect = subprocess.run(["docker", "image", "inspect", self.image, "--format", "{{.Id}}"],
                                     capture_output=True, text=True)
        return {"executor": "docker", "image": self.image, "image_id": inspect.stdout.strip(),
                "built_now": built, "dockerfile": self.dockerfile(), "network": self.env.network}

    def run(self, workdir: Path, argv: list[str], out_dir: Path, timeout: float) -> ExecResult:
        out_dir.mkdir(parents=True, exist_ok=True)
        name = f"asr-{uuid.uuid4().hex[:12]}"
        cmd = ["docker", "run", "--rm", "--name", name, f"--network={self.env.network}",
               "--memory=2g", "-v", f"{workdir.resolve()}:/work", "-v", f"{out_dir.resolve()}:/out",
               "-w", "/work"]
        for k, v in self.expand_env(workdir).items():
            cmd += ["-e", f"{k}={v}"]
        cmd += [self.image, *argv]
        t0 = time.monotonic()
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=timeout)
            return ExecResult(proc.returncode, proc.stdout, proc.stderr, round(time.monotonic() - t0, 2),
                              command=argv)
        except subprocess.TimeoutExpired as exc:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
            out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            return ExecResult(-1, out, "timeout", round(time.monotonic() - t0, 2), timed_out=True, command=argv)
