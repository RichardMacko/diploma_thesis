import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture
def isolated_layout(tmp_path, monkeypatch):
    """Point every framework location at a temporary directory."""
    for var, sub in (("ASR_WORKSPACE", "workspace"), ("ASR_TASKS_DIR", "tasks"), ("ASR_ORACLE_DIR", "oracle"),
                     ("ASR_KNOWLEDGE_DIR", "knowledge"), ("ASR_INTAKE_DIR", "intake")):
        (tmp_path / sub).mkdir()
        monkeypatch.setenv(var, str(tmp_path / sub))
    return tmp_path


def git(cwd, *args):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=cwd, check=True, capture_output=True,
                          text=True, env=env).stdout.strip()
