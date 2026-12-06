"""Agent sandboxes: a snapshot of exactly one upstream revision, with NO upstream history.

``git archive`` exports the tree of the requested revision into a fresh directory, which
gets its own single-commit Git repository (tag ``base``). Because the upstream history is
absent, an agent working in the sandbox cannot discover later commits (such as the
historical fix) through ``git log`` or the object database.
"""
from __future__ import annotations

import io
import os
import shutil
import stat
import tarfile
from dataclasses import dataclass
from pathlib import Path

from asr.util import git
from asr.workspace.mirror import Mirror

_GIT_ENV = {"GIT_AUTHOR_NAME": "asr", "GIT_AUTHOR_EMAIL": "asr@localhost",
            "GIT_COMMITTER_NAME": "asr", "GIT_COMMITTER_EMAIL": "asr@localhost",
            "GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z"}


def _git_env_cmd(sandbox: Path, *args: str) -> str:
    import subprocess
    env = {**os.environ, **_GIT_ENV}
    proc = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", *args],
                          cwd=sandbox, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc.stdout


def remove_tree(path: Path) -> None:
    def onexc(func, p, _exc):  # Git marks object files read-only on Windows
        os.chmod(p, stat.S_IWRITE)
        func(p)
    if path.exists():
        shutil.rmtree(path, onexc=onexc)


@dataclass
class Sandbox:
    path: Path
    upstream_revision: str | None = None

    # -- file access --------------------------------------------------------------
    def file(self, rel: str) -> Path:
        p = (self.path / rel).resolve()
        if not p.is_relative_to(self.path.resolve()):
            raise ValueError(f"path escapes sandbox: {rel}")
        return p

    def read(self, rel: str) -> str:
        return self.file(rel).read_text(encoding="utf-8")

    def write(self, rel: str, text: str) -> None:
        p = self.file(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")

    def exists(self, rel: str) -> bool:
        return self.file(rel).exists()

    def python_files(self, under: str = "") -> list[str]:
        root = self.file(under) if under else self.path
        out = []
        for p in root.rglob("*.py"):
            if ".git" in p.parts:
                continue
            out.append(p.relative_to(self.path).as_posix())
        return sorted(out)

    # -- versioning inside the sandbox ------------------------------------------------
    def commit(self, message: str, tag: str | None = None) -> str:
        _git_env_cmd(self.path, "add", "-A")
        _git_env_cmd(self.path, "commit", "-q", "--allow-empty", "-m", message)
        if tag:
            _git_env_cmd(self.path, "tag", "-f", tag)
        return _git_env_cmd(self.path, "rev-parse", "HEAD").strip()

    def diff(self, against: str = "base", exclude: list[str] | None = None) -> str:
        """Working tree (incl. untracked files) relative to ``against``."""
        _git_env_cmd(self.path, "add", "-A", "--intent-to-add")
        spec = ["--", "."] + [f":(exclude){e}" for e in (exclude or [])]
        return _git_env_cmd(self.path, "diff", against, *spec)

    def changed_files(self, against: str = "base") -> list[str]:
        _git_env_cmd(self.path, "add", "-A", "--intent-to-add")
        out = _git_env_cmd(self.path, "diff", "--name-only", against)
        return [l for l in out.splitlines() if l.strip()]

    def show(self, rev: str, rel: str) -> str:
        return _git_env_cmd(self.path, "show", f"{rev}:{rel}")

    def restore(self, rev: str = "HEAD") -> None:
        _git_env_cmd(self.path, "reset", "-q", "--hard", rev)
        _git_env_cmd(self.path, "clean", "-q", "-fdx")

    def copy_to(self, dest: Path) -> "Sandbox":
        if dest.exists():
            remove_tree(dest)
        shutil.copytree(self.path, dest, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        return Sandbox(dest, self.upstream_revision)


def create_sandbox(mirror: Mirror, revision: str, dest: Path) -> Sandbox:
    if dest.exists():
        remove_tree(dest)
    dest.mkdir(parents=True)
    data = mirror.archive(revision)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(dest, filter="data")
    _git_env_cmd(dest, "init", "-q")
    _git_env_cmd(dest, "config", "core.autocrlf", "false")
    sb = Sandbox(dest, upstream_revision=revision)
    sb.commit(f"asr: snapshot of upstream revision {revision[:12]} (history removed)", tag="base")
    return sb
