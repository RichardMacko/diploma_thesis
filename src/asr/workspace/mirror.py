"""Bare upstream mirrors under ``workspace/projects/<project>/mirror.git``."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from asr.paths import layout
from asr.util import git


@dataclass
class Mirror:
    path: Path
    url: str

    def has_commit(self, rev: str) -> bool:
        out = git("--git-dir", str(self.path), "cat-file", "-t", rev, check=False).strip()
        return out == "commit"

    def resolve(self, rev: str) -> str:
        return git("--git-dir", str(self.path), "rev-parse", f"{rev}^{{commit}}").strip()

    def archive(self, rev: str) -> bytes:
        import subprocess
        # no line-ending conversion: the snapshot must be byte-identical to the upstream blobs
        proc = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "--git-dir", str(self.path),
                               "archive", "--format=tar", rev],
                              capture_output=True)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.decode("utf-8", "replace"))
        return proc.stdout

    def diff(self, a: str, b: str, *paths: str) -> str:
        return git("--git-dir", str(self.path), "diff", a, b, "--", *paths)

    def show(self, rev: str, path: str) -> str:
        return git("--git-dir", str(self.path), "show", f"{rev}:{path}")

    def changed_files(self, a: str, b: str) -> list[str]:
        out = git("--git-dir", str(self.path), "diff", "--name-only", a, b)
        return [l for l in out.splitlines() if l.strip()]


def ensure_mirror(project: str, url: str, source: str | None = None, fetch: bool = False) -> Mirror:
    """Create (once) a bare mirror. ``source`` may be a local clone used instead of the network."""
    path = layout().project_dir(project) / "mirror.git"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        git("clone", "--mirror", "--quiet", source or url, str(path))
        if source:
            git("--git-dir", str(path), "remote", "set-url", "origin", url)
    elif fetch:
        git("--git-dir", str(path), "fetch", "--quiet", "--prune", "origin", check=False)
    return Mirror(path=path, url=url)
