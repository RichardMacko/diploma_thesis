from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from asr.paths import layout


@dataclass
class Oracle:
    task: str
    buggy_revision: str
    fix_revision: str
    fix_reference: str = ""
    hidden_test_files: list[str] = field(default_factory=list)
    hidden_tests: list[str] = field(default_factory=list)
    notes: str = ""


def load_oracle(task_id: str) -> Oracle | None:
    p = layout().oracle / task_id / "oracle.toml"
    if not p.exists():
        return None
    d = tomllib.loads(p.read_text(encoding="utf-8"))
    return Oracle(task=d["task"], buggy_revision=d["buggy_revision"], fix_revision=d["fix_revision"],
                  fix_reference=d.get("fix_reference", ""), hidden_test_files=d.get("hidden_test_files", []),
                  hidden_tests=d.get("hidden_tests", []), notes=d.get("notes", ""))
