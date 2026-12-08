"""Apply mutants to a working copy, run the tests, classify the outcome, restore."""
from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from asr.execution.pytest_runner import PytestRunner, baseline_seconds

MIN_MUTANT_TIMEOUT = 120         # seconds; a mutant run longer than this (or 5x the unmutated run) is a hang
from asr.mutation.operators import Mutant

KILLED, SURVIVED, INVALID, ERROR = "killed", "survived", "invalid", "error"


@dataclass
class MutantResult:
    mutant: Mutant
    status: str                     # killed | survived | invalid | error
    killing_tests: list[str] = field(default_factory=list)
    kill_kinds: list[str] = field(default_factory=list)
    run_status: str = ""
    log_dir: str = ""
    note: str = ""                  # e.g. "claimed-equivalent: ..."

    def to_dict(self) -> dict[str, Any]:
        return {**self.mutant.to_dict(), "status": self.status, "killing_tests": self.killing_tests,
                "kill_kinds": self.kill_kinds, "run_status": self.run_status, "log_dir": self.log_dir,
                "note": self.note}


def mutant_diff(m: Mutant, source: str) -> str:
    mutated = m.apply(source)
    return "".join(difflib.unified_diff(source.splitlines(True), mutated.splitlines(True),
                                        f"a/{m.file}", f"b/{m.file}", n=2))


class MutationEngine:
    def __init__(self, runner: PytestRunner):
        self.runner = runner

    def mutant_timeout(self, selection: list[str]) -> float:
        """Upper bound for one mutant run. A mutant that makes the tests hang is killed (status timeout);
        waiting the general executor limit for it (10 minutes) adds nothing. Standard practice in mutation
        testing: a multiple of the unmutated run, with a floor."""
        base = baseline_seconds(self.runner.history, selection)
        return max(MIN_MUTANT_TIMEOUT, 5 * base) if base else MIN_MUTANT_TIMEOUT

    def evaluate(self, workdir: Path, mutants: list[Mutant], selection: list[str],
                 label: str = "mutant") -> list[MutantResult]:
        results = []
        limit = self.mutant_timeout(selection)
        for m in mutants:
            path = workdir / m.file
            original = path.read_text(encoding="utf-8")
            try:
                path.write_text(m.apply(original), encoding="utf-8", newline="\n")
                run = self.runner.run(workdir, selection, f"{label}-{m.id}-{m.operator}", timeout=limit)
            finally:
                path.write_text(original, encoding="utf-8", newline="\n")
            if run.status == "pass":
                status = SURVIVED
            elif run.status in ("fail", "timeout"):
                status = KILLED
            elif run.status == "collection-error":
                status = INVALID
            else:
                status = ERROR
            killing = [o.nodeid for o in run.failing]
            kinds = sorted({o.kind for o in run.failing if o.kind} | ({"timeout"} if run.status == "timeout" else set()))
            results.append(MutantResult(m, status, killing, kinds, run.status, run.log_dir))
        return results


def summarize(results: list[MutantResult]) -> dict[str, Any]:
    c = {KILLED: 0, SURVIVED: 0, INVALID: 0, ERROR: 0}
    equivalent = 0
    for r in results:
        c[r.status] = c.get(r.status, 0) + 1
        if r.status == SURVIVED and r.note.startswith("claimed-equivalent"):
            equivalent += 1
    valid = c[KILLED] + c[SURVIVED]
    adj = valid - equivalent
    return {**c, "total": len(results), "claimed_equivalent": equivalent,
            "score": round(c[KILLED] / valid, 3) if valid else None,
            "score_excluding_claimed_equivalent": round(c[KILLED] / adj, 3) if adj else None}
