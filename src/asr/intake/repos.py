"""Repository registry: ``intake/repos/<project>.toml``.

One small, versioned file per repository: URL, GitHub slug, default split for its tasks and
how the test environment is obtained:

  * ``environment_source = "detect"`` (phase F2, default): the environment is detected for every
    candidate from its buggy revision (:mod:`asr.intake.profile`); ``env_overrides`` are applied on
    top and ``accepted_blockers`` lists blocker kinds the curator accepted;
  * ``environment_source = "task:<id>"``: one fixed environment copied from an existing task
    (``--env-from-task``, phase F1 behaviour, kept for compatibility).
"""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from asr.paths import layout
from asr.tomlwrite import dumps
from asr.util import now_iso
from asr.workspace import ensure_mirror
from asr.workspace.mirror import Mirror

_GITHUB = re.compile(r"github\.com[:/](?P<owner>[\w.-]+)/(?P<repo>[\w.-]+?)(?:\.git)?/?$")


def github_slug(url: str) -> str | None:
    m = _GITHUB.search(url.strip())
    return f"{m['owner']}/{m['repo']}" if m else None


def project_name(url: str) -> str:
    slug = github_slug(url)
    name = slug.split("/")[1] if slug else Path(url.rstrip("/")).name.removesuffix(".git")
    return re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")


def repos_dir() -> Path:
    return layout().intake / "repos"


@dataclass
class RepoRecord:
    project: str
    url: str
    github: str | None = None
    default_split: str = "heldout"
    environment: dict[str, Any] = field(default_factory=dict)
    tests: dict[str, Any] = field(default_factory=dict)
    environment_source: str = "none"
    added: str = ""
    env_overrides: dict[str, Any] = field(default_factory=dict)
    accepted_blockers: list[str] = field(default_factory=list)

    @property
    def detects_environment(self) -> bool:
        return self.environment_source == "detect"

    @property
    def path(self) -> Path:
        return repos_dir() / f"{self.project}.toml"

    def mirror(self, source: str | None = None, fetch: bool = False) -> Mirror:
        return ensure_mirror(self.project, self.url, source=source, fetch=fetch)

    def save(self) -> Path:
        data = {"project": self.project, "url": self.url, "github": self.github,
                "default_split": self.default_split, "environment_source": self.environment_source,
                "added": self.added, "accepted_blockers": self.accepted_blockers or None,
                "env_overrides": self.env_overrides or None,
                "environment": self.environment or None, "tests": self.tests or None}
        header = ("Repository registry entry (asr intake). Versioned; contains no fix information.\n"
                  "default_split: split proposed for new tasks of this project (confirmed at review).")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(dumps(data, header), encoding="utf-8", newline="\n")
        return self.path


def load_repo(project: str) -> RepoRecord:
    p = repos_dir() / f"{project}.toml"
    if not p.exists():
        raise FileNotFoundError(f"repository {project!r} is not registered; run: asr repo add <url>")
    d = tomllib.loads(p.read_text(encoding="utf-8"))
    return RepoRecord(project=d["project"], url=d["url"], github=d.get("github"),
                      default_split=d.get("default_split", "heldout"), environment=d.get("environment", {}),
                      tests=d.get("tests", {}), environment_source=d.get("environment_source", "none"),
                      added=d.get("added", ""), env_overrides=d.get("env_overrides", {}),
                      accepted_blockers=list(d.get("accepted_blockers", [])))


def list_repos() -> list[RepoRecord]:
    return [load_repo(p.stem) for p in sorted(repos_dir().glob("*.toml"))] if repos_dir().exists() else []


def add_repo(url: str, project: str | None = None, env_from_task: str | None = None,
             default_split: str | None = None, mirror_source: str | None = None, fetch: bool = False,
             accept_blockers: list[str] | None = None, env_overrides: dict[str, Any] | None = None,
             detect_env: bool = False) -> RepoRecord:
    project = project or project_name(url)
    existing = repos_dir() / f"{project}.toml"
    rec = load_repo(project) if existing.exists() else RepoRecord(project=project, url=url, github=github_slug(url),
                                                                  added=now_iso()[:10])
    if rec.url != url:
        raise ValueError(f"project {project!r} is already registered for {rec.url}")
    if env_from_task and detect_env:
        raise ValueError("use either --env-from-task or --detect-env")
    if env_from_task:
        from asr.config import load_task
        task = load_task(env_from_task)
        raw = tomllib.loads(task.path.read_text(encoding="utf-8"))
        rec.environment = dict(raw.get("environment", {}))
        rec.tests = {"generated_test_path": raw.get("tests", {}).get("generated_test_path",
                                                                     "tests/test_asr_generated.py")}
        rec.environment_source = f"task:{env_from_task}"
    elif detect_env or rec.environment_source in ("none", "detect"):
        rec.environment_source = "detect"
        rec.environment = {}
        rec.tests = rec.tests or {"generated_test_path": "tests/test_asr_generated.py"}
    if accept_blockers:
        from asr.intake.profile import BLOCKER_KINDS
        bad = [b for b in accept_blockers if b not in BLOCKER_KINDS]
        if bad:
            raise ValueError(f"unknown blocker kind(s) {bad}; known: {', '.join(BLOCKER_KINDS)}")
        rec.accepted_blockers = sorted(set(rec.accepted_blockers) | set(accept_blockers))
    if env_overrides:
        rec.env_overrides = {**rec.env_overrides, **env_overrides}
    if default_split:
        rec.default_split = default_split
    rec.mirror(source=mirror_source, fetch=fetch)
    rec.save()
    return rec
