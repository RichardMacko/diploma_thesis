"""Agent-visible task definitions (``tasks/<id>/task.toml``) and run configuration.

The hidden oracle (``oracle/<id>/oracle.toml``) is deliberately NOT parsed here; see
:mod:`asr.evaluation.oracle`. Nothing in this module knows the fix revision.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from asr.paths import layout


@dataclass
class Environment:
    executor: str = "docker"              # docker | local
    base_image: str = "python:3.12-slim"
    pip: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    pytest_args: list[str] = field(default_factory=list)
    timeout_seconds: int = 180
    per_test_timeout: int = 60
    python: str = "python"               # interpreter for the local executor
    network: str = "none"                # docker network for test runs ("none" = isolated)
    # How the project under test becomes importable. "pythonpath" (default, the original behaviour)
    # relies on ``env``; "package" installs a copy of the sandbox (--no-deps) inside the container
    # before every run, for code that needs its own distribution metadata (intake phase F2).
    install: str = "pythonpath"
    # How the image installs ``pip``: "pip" (original) or "uv" (intake F2). ``exclude_newer``
    # (YYYY-MM-DD, uv only) resolves dependencies as they were on that date.
    installer: str = "pip"
    exclude_newer: str = ""
    # install = "package" only: directories of local packages of the repository (uv workspace
    # members, path sources) installed from the copy before the project itself, e.g. "src/mcp-types".
    local_packages: list[str] = field(default_factory=list)

    def spec(self) -> dict[str, Any]:
        """The part that defines the Docker image (hash -> image tag).

        New fields enter the spec only when they differ from their defaults, so the image tag of
        every existing task (and the replayability of recorded runs) stays unchanged.
        """
        spec: dict[str, Any] = {"base_image": self.base_image, "pip": sorted(self.pip)}
        if self.install != "pythonpath":
            spec["install"] = self.install
        if self.installer != "pip":
            from asr.execution.docker import UV_VERSION
            spec["installer"] = f"{self.installer}=={UV_VERSION}" if self.installer == "uv" else self.installer
        if self.exclude_newer:
            spec["exclude_newer"] = self.exclude_newer
        return spec


@dataclass
class TestSettings:
    generated_test_path: str = "tests/test_asr_generated.py"
    regression: list[str] = field(default_factory=list)
    style_reference: str | None = None


@dataclass
class Task:
    id: str
    project: str
    repo_url: str
    revision: str
    bug_title: str
    bug_report: str
    environment: Environment
    tests: TestSettings
    source_hints: list[str] = field(default_factory=list)
    split: str = "development"           # development | heldout (skill evolution only learns from development)
    path: Path | None = None
    # --- task lifecycle and provenance (all optional; defaults keep hand-written tasks valid) ---
    status: str = "ready"                # draft | ready | rejected  (only "ready" tasks run by default)
    mode: str = "historical"             # historical (fix in history = oracle) | exploratory (no oracle)
    bug_source: str = "manual"           # manual | issue | changelog | model | finding  (origin of the bug report)
    hints_policy: str = "unspecified"    # none | issue | oracle-files  (how source_hints were chosen)

    def metadata(self) -> dict[str, Any]:
        """Lifecycle/provenance fields for run records. Not part of the agent's prompt material."""
        return {"split": self.split, "status": self.status, "mode": self.mode,
                "bug_source": self.bug_source, "hints_policy": self.hints_policy}

    def agent_view(self) -> dict[str, Any]:
        """Everything the agent may see about the task."""
        return {
            "id": self.id,
            "project": self.project,
            "repository": self.repo_url,
            "revision": self.revision,
            "bug_title": self.bug_title,
            "bug_report": self.bug_report,
            "source_hints": self.source_hints,
        }


def load_task(task: str | Path) -> Task:
    p = Path(task)
    if not p.exists():
        p = layout().tasks / str(task) / "task.toml"
    elif p.is_dir():
        p = p / "task.toml"
    data = tomllib.loads(p.read_text(encoding="utf-8"))
    repo = data["repository"]
    bug = data["bug"]
    env = Environment(**data.get("environment", {}))
    tests = TestSettings(**data.get("tests", {}))
    task = Task(
        id=data["id"], project=data["project"], repo_url=repo["url"], revision=repo["revision"],
        bug_title=bug["title"], bug_report=bug["report"].strip(), environment=env, tests=tests,
        source_hints=bug.get("source_hints", []), split=data.get("split", "development"), path=p,
        status=data.get("status", "ready"), mode=data.get("mode", "historical"),
        bug_source=bug.get("source", "manual"), hints_policy=bug.get("hints_policy", "unspecified"),
    )
    for name, value, allowed in (("status", task.status, TASK_STATUSES), ("mode", task.mode, TASK_MODES),
                                 ("install", env.install, INSTALL_MODES), ("installer", env.installer, INSTALLERS),
                                 ("hints_policy", task.hints_policy, HINTS_POLICIES),
                                 ("split", task.split, SPLITS)):
        if value not in allowed:
            raise ValueError(f"{p}: {name} must be one of {allowed}, not {value!r}")
    return task


TASK_STATUSES = ("draft", "ready", "rejected")
TASK_MODES = ("historical", "exploratory")
HINTS_POLICIES = ("none", "issue", "oracle-files", "finding", "unspecified")
SPLITS = ("development", "heldout")
INSTALL_MODES = ("pythonpath", "package")
INSTALLERS = ("pip", "uv")


def list_tasks() -> list[Task]:
    root = layout().tasks
    out = []
    for p in sorted(root.glob("*/task.toml")):
        try:
            out.append(load_task(p))
        except Exception:  # noqa: BLE001 - a broken task file must not break listing
            continue
    return out


@dataclass
class RunConfig:
    provider: str = "claude-code"
    model: str | None = "sonnet"
    max_testgen_attempts: int = 3
    max_repair_attempts: int = 3
    max_test_revisions: int = 1          # repair says the test is wrong -> revise it (then repair again)
    max_improvement_iterations: int = 3
    stability_reruns: int = 3
    commit_shadow: bool = True
    evaluate: bool = True
    replay_from: str | None = None       # run id whose LLM transcript is replayed
    skill_overrides: dict[str, str] = field(default_factory=dict)   # name -> version
    disabled_stages: list[str] = field(default_factory=list)        # ablations, e.g. ["improve"]
    disabled_skills: list[str] = field(default_factory=list)        # ablations
    allow_draft: bool = False            # run a task that has not been approved (status != ready)
    experience: str = "latest"           # experience snapshot: "latest" | "off" | "<snapshot id>" (recorded)
    assessment: str | None = None        # skill assessment this run belongs to (asr.skills.assessment)
    arm: str | None = None               # "baseline" | "candidate" within that assessment
    reflect: bool = True                 # after the run, a model writes lessons from its whole record

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)
