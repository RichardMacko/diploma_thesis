"""Historical mode, step 1: mine candidate fix commits from a mirror (offline, Git CLI only).

A commit is a *candidate* when it
  1. changes library source code AND tests (a fix with a regression test), and
  2. its message mentions interruption-safety vocabulary (cancel, shield, timeout, aclose, ...).
Candidates are ranked by a transparent score; every point of the score is listed in
``Candidate.reasons`` so the ranking can be audited and reported in the thesis.
Ranking is only a pre-selection: real verification happens in :mod:`asr.intake.verify`.
"""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from typing import Any

from asr.intake.models import Candidate
from asr.mutation import generate_mutants
from asr.mutation.scope import changed_functions
from asr.paths import layout
from asr.util import git
from asr.workspace.mirror import Mirror

# --- file classification ------------------------------------------------------------------------
_NON_SOURCE_DIRS = ("docs", "doc", "examples", "example", "benchmarks", "benchmark", "scripts", ".github", "tools")


def is_test_file(path: str) -> bool:
    parts = path.split("/")
    name = parts[-1]
    return (any(p in ("tests", "test", "testing") for p in parts[:-1]) or name.startswith("test_")
            or name.endswith("_test.py") or name == "conftest.py")


def is_test_module(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return path.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


def is_source_file(path: str) -> bool:
    return path.endswith(".py") and not is_test_file(path) and path.split("/")[0] not in _NON_SOURCE_DIRS \
        and path.rsplit("/", 1)[-1] not in ("setup.py", "noxfile.py", "conftest.py")


def is_changelog(path: str) -> bool:
    low = path.lower()
    return any(k in low for k in ("changelog", "changes", "news", "history", "versionhistory", "release-notes"))


# --- message scoring ----------------------------------------------------------------------------
INTERRUPTION_TERMS: dict[str, tuple[str, float]] = {
    "cancel": (r"\bcancel\w*", 3), "shield": (r"\bshield\w*", 3),
    "interrupt": (r"\binterrupt\w*|keyboardinterrupt", 3), "aclose": (r"\baclose\b", 2),
    "timeout": (r"\btime ?outs?\b|\bdeadlines?\b", 2), "disconnect": (r"\bdisconnect\w*", 2),
    "abort": (r"\babort\w*", 2), "leak": (r"\bleak\w*", 2), "hang": (r"\bhang\w*|\bdeadlock\w*", 2),
    "baseexception": (r"\bbaseexception\b", 2), "cleanup": (r"\bclean ?up\w*", 1),
    "finally": (r"\bfinally\b", 1), "close": (r"\bclos(?:e|ed|es|ing)\b", 1), "broken": (r"\bbroken\b", 1),
    "race": (r"\braces?\b|\bracing\b", 1),
}
FIX_TERMS = r"\b(fix\w*|prevent\w*|avoid\w*|ensur\w*|correct\w*|bug)\b"
NEGATIVE_TERMS: dict[str, tuple[str, float]] = {
    "flaky test": (r"\bflak\w*", -3),
    "test timeout tuning": (r"(relax|increas|doubl|bump|rais)\w*\s+(the\s+)?(\w+\s+)?time ?outs?", -3),
    "documentation": (r"\b(docs?|documentation|typos?|readme)\b", -2),
    "tooling": (r"\b(ci|workflow|pre-commit|mypy|lint\w*|typing|changelog)\b", -1),
    "feature wording": (r"^(add|added|adds|implement\w*|introduc\w*)\b", -1),
    "deprecation/refactor": (r"\b(deprecat\w*|refactor\w*)\b", -1),
}
MIN_INTERRUPTION_SCORE = 2.0


def score_message(subject: str, body: str) -> tuple[float, float, list[str], list[str]]:
    """(interruption_score, total_score, keywords, reasons)"""
    s, b = subject.lower(), body.lower()
    inter, keywords, reasons = 0.0, [], []
    for name, (pat, w) in INTERRUPTION_TERMS.items():
        if re.search(pat, s):
            inter += w
            keywords.append(name)
            reasons.append(f"+{w:g} '{name}' in subject")
        elif re.search(pat, b):
            inter += w / 2
            keywords.append(name)
            reasons.append(f"+{w / 2:g} '{name}' in body")
    total = inter
    if re.search(FIX_TERMS, s):
        total += 1
        reasons.append("+1 fix wording")
    for name, (pat, w) in NEGATIVE_TERMS.items():
        if re.search(pat, s):
            total += w
            reasons.append(f"{w:g} {name}")
    return inter, total, keywords, reasons


# --- git log parsing ------------------------------------------------------------------------------
_REC, _FLD, _END = "\x1e", "\x1f", "\x1d"


def _clean_path(p: str) -> str:
    if " => " in p:
        p = re.sub(r"\{([^{}]*?) => ([^{}]*?)\}", r"\2", p)
        if " => " in p:
            p = p.split(" => ", 1)[1]
    return re.sub(r"/+", "/", p).strip("/")


def log_commits(mirror: Mirror, ref: str = "HEAD", since: str | None = None,
                until: str | None = None, max_count: int | None = None) -> list[dict[str, Any]]:
    args = ["-c", "core.quotepath=false", "--git-dir", str(mirror.path), "log", ref, "--first-parent",
            "--diff-merges=first-parent", "--numstat", "--date=iso-strict",
            f"--format={_REC}%H{_FLD}%P{_FLD}%ad{_FLD}%s{_FLD}%b{_END}"]
    if since:
        args.append(f"--since={since}")
    if until:
        args.append(f"--until={until}")
    if max_count:
        args.append(f"--max-count={max_count}")
    out = git(*args)
    commits = []
    for rec in out.split(_REC)[1:]:
        head, _, stats = rec.partition(_END)
        sha, parents, date, subject, body = (head.split(_FLD) + [""] * 5)[:5]
        files = []
        for line in stats.strip().splitlines():
            parts = line.split("\t")
            if len(parts) != 3:
                continue
            ins, dels, path = parts
            files.append((_clean_path(path), int(ins) if ins.isdigit() else 0, int(dels) if dels.isdigit() else 0))
        commits.append({"sha": sha, "parents": parents.split(), "date": date, "subject": subject.strip(),
                        "body": body.strip(), "files": files})
    return commits


def oracle_fix_index() -> dict[str, list[str]]:
    """fix revision -> task ids that already use it as their oracle (curator side may read oracle/)."""
    idx: dict[str, list[str]] = {}
    root = layout().oracle
    for p in sorted(root.glob("*/oracle.toml")) if root.exists() else []:
        try:
            fix = tomllib.loads(p.read_text(encoding="utf-8")).get("fix_revision", "")
        except tomllib.TOMLDecodeError:
            continue
        if fix:
            idx.setdefault(fix, []).append(p.parent.name)
    return idx


def mutation_relevance(mirror: Mirror, parent: str, sha: str, source_files: list[str]) -> dict[str, int]:
    """Which interruption-safety mutants our operators can create in the functions the fix changed."""
    counts: dict[str, int] = {}
    for f in source_files:
        new = git("--git-dir", str(mirror.path), "show", f"{sha}:{f}", check=False)
        if not new:
            continue
        old = git("--git-dir", str(mirror.path), "show", f"{parent}:{f}", check=False)
        try:
            fns = changed_functions(old, new)
            for m in generate_mutants(new, f, functions=fns):
                counts[m.operator] = counts.get(m.operator, 0) + 1
        except SyntaxError:
            continue
    return counts


@dataclass
class MiningResult:
    stats: dict[str, Any]
    candidates: list[Candidate]

    def to_dict(self) -> dict[str, Any]:
        return {"stats": self.stats, "candidates": [c.to_dict() for c in self.candidates]}


def mine(mirror: Mirror, ref: str = "HEAD", since: str | None = None, until: str | None = None,
         relevance: bool = True) -> MiningResult:
    commits = log_commits(mirror, ref, since, until)
    fix_index = oracle_fix_index()
    stats = {"ref": ref, "head": mirror.resolve(ref), "since": since, "until": until,
             "commits_scanned": len(commits), "change_source_and_tests": 0, "interruption_vocabulary": 0,
             "candidates": 0, "min_interruption_score": MIN_INTERRUPTION_SCORE}
    out: list[Candidate] = []
    for c in commits:
        if not c["parents"]:
            continue
        paths = [f for f, _, _ in c["files"]]
        src = [f for f in paths if is_source_file(f)]
        tests = [f for f in paths if is_test_file(f)]
        if not src or not tests:
            continue
        stats["change_source_and_tests"] += 1
        inter, score, keywords, reasons = score_message(c["subject"], c["body"])
        if inter < MIN_INTERRUPTION_SCORE:
            continue
        stats["interruption_vocabulary"] += 1
        other = [f for f in paths if f not in src and f not in tests]
        src_lines = sum(i + d for f, i, d in c["files"] if f in src)
        if any(is_changelog(f) for f in other):
            score += 1
            reasons.append("+1 changelog entry (user-visible fix)")
        if src_lines > 400:
            score -= 2
            reasons.append(f"-2 large source change ({src_lines} lines)")
        elif src_lines > 150:
            score -= 1
            reasons.append(f"-1 medium source change ({src_lines} lines)")
        pr = re.search(r"\(#(\d+)\)\s*$", c["subject"]) or re.search(r"#(\d+)", c["subject"])
        cand = Candidate(sha=c["sha"], parents=c["parents"], date=c["date"], subject=c["subject"], body=c["body"],
                         pr=int(pr.group(1)) if pr else None, source_files=src, test_files=tests, other_files=other,
                         insertions=sum(i for _, i, _ in c["files"]), deletions=sum(d for _, _, d in c["files"]),
                         keywords=keywords, score=score, reasons=reasons,
                         covered_by=fix_index.get(c["sha"], []))
        if relevance:
            cand.mutants = mutation_relevance(mirror, c["parents"][0], c["sha"], src)
            n = sum(cand.mutants.values())
            if n:
                bonus = 1.5 if n >= 3 else 1
                cand.score += bonus
                cand.reasons.append(f"+{bonus:g} {n} interruption-safety mutant(s) in changed functions")
            else:
                cand.reasons.append("+0 no mutant from our operators in changed functions")
        out.append(cand)
    out.sort(key=lambda c: c.date, reverse=True)   # ties: newest first
    out.sort(key=lambda c: -c.score)               # stable: highest score first
    stats["candidates"] = len(out)
    return MiningResult(stats, out)
