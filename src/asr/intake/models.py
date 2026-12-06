"""Data model of the intake workflow (shared by historical and exploratory modes)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

INTAKE_SCHEMA = 1


@dataclass
class TaskSource:
    """Where a task comes from.

    historical:  kind="commit",  ref=<fix sha>,   parent=<buggy sha>
    exploratory: kind="finding", ref=<finding id>, parent=<scanned revision> (phase F6)
    """
    mode: str
    kind: str
    ref: str
    parent: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Candidate:
    """A commit from the history that may fix an interruption-safety bug."""
    sha: str
    parents: list[str]
    date: str
    subject: str
    body: str
    pr: int | None
    source_files: list[str]
    test_files: list[str]
    other_files: list[str]
    insertions: int
    deletions: int
    keywords: list[str]
    score: float
    reasons: list[str]
    mutants: dict[str, int] | None = None        # operator -> count in the functions the fix changed
    covered_by: list[str] = field(default_factory=list)   # existing tasks whose oracle uses this fix

    @property
    def short(self) -> str:
        return self.sha[:7]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Finding:
    """Exploratory mode (phase F6): a suspected problem at a revision, found by ``asr.intake.scan``."""
    id: str
    revision: str
    file: str
    function: str
    rule: str
    description: str
    confidence: str = "unknown"          # high | medium | low
    line: int = 0
    statement: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
