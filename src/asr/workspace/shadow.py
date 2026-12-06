"""Shadow repository: one Git repository per target project holding experiment artifacts.

Layout::

    workspace/projects/<project>/shadow/
        README.md
        experiments/<run-id>/   run.json, report.md, events.jsonl, tests/, patches/, logs/, llm/
        notes/                  free-form research notes about the project

The upstream mirror is never written to; the framework repository never contains target code.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from asr.paths import layout

_ENV = {"GIT_AUTHOR_NAME": "asr-framework", "GIT_AUTHOR_EMAIL": "asr@localhost",
        "GIT_COMMITTER_NAME": "asr-framework", "GIT_COMMITTER_EMAIL": "asr@localhost"}


class ShadowRepo:
    def __init__(self, project: str, root: Path | None = None):
        self.project = project
        self.path = root or layout().project_dir(project) / "shadow"

    def _git(self, *args: str, check: bool = True) -> str:
        proc = subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=self.path,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env={**os.environ, **_ENV})
        if check and proc.returncode != 0:
            raise RuntimeError(f"shadow git {' '.join(args)}: {proc.stderr}")
        return proc.stdout

    def ensure(self, upstream_url: str) -> "ShadowRepo":
        if not (self.path / ".git").exists():
            (self.path / "experiments").mkdir(parents=True, exist_ok=True)
            (self.path / "notes").mkdir(exist_ok=True)
            (self.path / "notes" / ".gitkeep").write_text("")
            (self.path / "README.md").write_text(
                f"# Shadow repository: {self.project}\n\n"
                f"Upstream: {upstream_url}\n\n"
                "Experiment artifacts produced by the ASR framework. The upstream repository is\n"
                "never modified; every experiment directory records the upstream revision,\n"
                "the skill versions and the model used.\n", encoding="utf-8")
            self._git("init", "-q")
            self._git("add", "-A")
            self._git("commit", "-q", "-m", f"Initialise shadow repository for {self.project}")
        return self

    def experiment_dir(self, run_id: str) -> Path:
        d = self.path / "experiments" / run_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def commit_experiment(self, run_id: str, message: str) -> str | None:
        self._git("add", "-A", f"experiments/{run_id}")
        if not self._git("status", "--porcelain", f"experiments/{run_id}").strip():
            return None
        self._git("commit", "-q", "-m", message)
        return self._git("rev-parse", "HEAD").strip()

    def head(self) -> str | None:
        out = self._git("rev-parse", "HEAD", check=False).strip()
        return out or None
