"""Docker executor: one image per environment spec (content-addressed tag), one container per run."""
from __future__ import annotations

import json
import shlex
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from asr.execution.base import ExecResult, Executor
from asr.util import short_hash

UV_VERSION = "0.13.13"          # pinned: part of the image spec when installer = "uv"

# install = "package": install a copy of the sandbox (never the sandbox itself, so no build
# artefacts appear in the agent's diff) without dependencies and offline, then run the command.
_PACKAGE_RUN = (
    'rm -rf /tmp/asr-pkg && mkdir -p /tmp/asr-pkg && cp -a /work/. /tmp/asr-pkg/ && rm -rf /tmp/asr-pkg/.git && '
    # the sandbox has no Git history: tell the VCS-versioning build plugins to use a fixed version
    'export SETUPTOOLS_SCM_PRETEND_VERSION="${SETUPTOOLS_SCM_PRETEND_VERSION:-0.0.0}" '
    'UV_DYNAMIC_VERSIONING_BYPASS="${UV_DYNAMIC_VERSIONING_BYPASS:-0.0.0}" '
    'POETRY_DYNAMIC_VERSIONING_BYPASS="${POETRY_DYNAMIC_VERSIONING_BYPASS:-0.0.0}" && '
    '@INSTALL@ @TARGETS@ >/tmp/asr-install.log 2>&1 || '
    '{ echo "asr: installing the project failed"; cat /tmp/asr-install.log; exit 4; }; '
    'exec "$@"')
_PACKAGE_INSTALL = {
    "uv": "uv pip install --system --no-deps --no-build-isolation --offline -q",
    "pip": "pip install --no-deps --no-build-isolation --no-index -q",
}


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
        if self.env.installer == "uv":
            lines.append("RUN " + json.dumps(["pip", "install", "--no-cache-dir", f"uv=={UV_VERSION}"]))
            if self.env.pip:
                bound = ["--exclude-newer", self.env.exclude_newer] if self.env.exclude_newer else []
                lines.append("RUN " + json.dumps(["uv", "pip", "install", "--system", "--no-cache", *bound,
                                                  *self.env.pip]))
        elif self.env.pip:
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

    def wrap(self, argv: list[str]) -> list[str]:
        if self.env.install == "pythonpath":
            return list(argv)
        if self.env.install == "package":
            targets = " ".join(shlex.quote(f"/tmp/asr-pkg/{d.strip('/')}") for d in self.env.local_packages)
            script = (_PACKAGE_RUN.replace("@INSTALL@", _PACKAGE_INSTALL[self.env.installer])
                      .replace("@TARGETS@", (targets + " /tmp/asr-pkg").strip()))
            return ["sh", "-c", script, "asr-run", *argv]
        raise ValueError(f"unknown install mode {self.env.install!r}")

    def run(self, workdir: Path, argv: list[str], out_dir: Path, timeout: float) -> ExecResult:
        out_dir.mkdir(parents=True, exist_ok=True)
        name = f"asr-{uuid.uuid4().hex[:12]}"
        cmd = ["docker", "run", "--rm", "--name", name, f"--network={self.env.network}",
               "--memory=2g", "-v", f"{workdir.resolve()}:/work", "-v", f"{out_dir.resolve()}:/out",
               "-w", "/work"]
        for k, v in self.expand_env(workdir).items():
            cmd += ["-e", f"{k}={v}"]
        cmd += [self.image, *self.wrap(argv)]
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
