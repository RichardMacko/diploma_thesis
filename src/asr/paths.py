"""Filesystem layout of the framework. Every location can be overridden with an env var."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _framework_root() -> Path:
    env = os.environ.get("ASR_HOME")
    if env:
        return Path(env).resolve()
    # src/asr/paths.py -> repository root
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Layout:
    root: Path

    @property
    def skills(self) -> Path:
        return Path(os.environ.get("ASR_SKILLS_DIR", self.root / "skills"))

    @property
    def tasks(self) -> Path:
        return Path(os.environ.get("ASR_TASKS_DIR", self.root / "tasks"))

    @property
    def oracle(self) -> Path:
        """Hidden evaluation data. Only :mod:`asr.evaluation` reads it."""
        return Path(os.environ.get("ASR_ORACLE_DIR", self.root / "oracle"))

    @property
    def workspace(self) -> Path:
        return Path(os.environ.get("ASR_WORKSPACE", self.root / "workspace"))

    @property
    def knowledge(self) -> Path:
        return Path(os.environ.get("ASR_KNOWLEDGE_DIR", self.root / "knowledge"))

    @property
    def intake(self) -> Path:
        """Curator-side task-preparation records (may describe the fix). Only :mod:`asr.intake` uses it."""
        return Path(os.environ.get("ASR_INTAKE_DIR", self.root / "intake"))

    def project_dir(self, project: str) -> Path:
        return self.workspace / "projects" / project


def layout() -> Layout:
    return Layout(_framework_root())
