"""Does the agent-visible task reveal the historical fix?

Deterministic checks (run at draft creation, after every edit and again at approval):

* **block**: the fix commit id (any 7+ character prefix), the fix's pull-request reference or URL,
  or oracle vocabulary appear in an agent-visible field;
* **warn**: identifiers that the fix *added* to the source and that do not occur anywhere in the
  buggy version of the changed files (e.g. ``shield``, ``checkpoint_if_cancelled``) appear in the
  title or description - they may hint at the solution;
* **info**: how ``source_hints`` / reference tests relate to the files the fix changed.

The check is conservative and cannot judge meaning; the human reviewer makes the final call.
"""
from __future__ import annotations

import re
from typing import Any

from asr.util import git
from asr.workspace.mirror import Mirror

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{3,}")
# Structural keywords such as ``finally`` / ``except`` / ``raise`` are deliberately NOT ignored:
# "wrap it in try/finally" reveals a fix just as much as an identifier does.
_STOP = {"self", "None", "True", "False", "await", "async", "return", "with", "pass", "import", "from", "else",
         "elif", "while", "class", "lambda", "noqa", "type", "this", "that", "test", "tests", "pytest", "assert",
         "def", "for", "not", "and"}


def added_identifiers(mirror: Mirror, parent: str, fix: str, source_files: list[str]) -> list[str]:
    if not source_files:
        return []
    diff = git("--git-dir", str(mirror.path), "diff", "-U0", parent, fix, "--", *source_files)
    plus = [l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
    added = {t for l in plus for t in _IDENT.findall(l)}
    before: set[str] = set()
    for f in source_files:
        before |= set(_IDENT.findall(git("--git-dir", str(mirror.path), "show", f"{parent}:{f}", check=False)))
    return sorted(t for t in added - before if t not in _STOP)


def check(fields: dict[str, Any], task_text: str, fix: dict[str, Any]) -> dict[str, Any]:
    """``fields``: title, report, source_hints, hints_policy, style_reference, regression.
    ``fix``: sha, pr, github, source_files, added_identifiers."""
    findings: list[dict[str, str]] = []
    sha = fix.get("sha") or ""
    visible = task_text + "\n" + "\n".join(str(fields.get(k, "")) for k in ("title", "report"))
    for n in range(len(sha), 6, -1):
        if sha[:n] and sha[:n] in visible:
            findings.append({"severity": "block", "field": "task", "message": f"fix commit id {sha[:n]} appears"})
            break
    pr = fix.get("pr")
    if pr:
        if re.search(rf"(?<![\w/])#{pr}\b|/pull/{pr}\b", visible):
            findings.append({"severity": "block", "field": "task",
                             "message": f"reference to the fix's pull request #{pr} appears"})
    for word in ("fix_revision", "hidden_tests", "oracle.toml"):
        if word in visible:
            findings.append({"severity": "block", "field": "task", "message": f"oracle vocabulary '{word}' appears"})
    text = (str(fields.get("title", "")) + "\n" + str(fields.get("report", ""))).lower()
    hits = [t for t in fix.get("added_identifiers", []) if re.search(rf"(?<![\w]){re.escape(t.lower())}(?![\w])", text)]
    for t in hits:
        findings.append({"severity": "warn", "field": "description",
                         "message": f"'{t}' was added by the fix and does not occur in the buggy code"})
    fix_files = set(fix.get("source_files", []))
    hints = set(fields.get("source_hints") or [])
    policy = fields.get("hints_policy")
    if policy == "oracle-files":
        findings.append({"severity": "info", "field": "source_hints",
                         "message": "hints are the files changed by the fix (localisation is given to the agent)"})
    elif hints and hints <= fix_files:
        findings.append({"severity": "info", "field": "source_hints",
                         "message": "all hints are files the fix changed (expected if the bug report names them)"})
    elif fix_files and not (hints & fix_files):
        findings.append({"severity": "info", "field": "source_hints",
                         "message": "no hint points to a file the fix changed (harder task)"})
    return {"blocking": any(f["severity"] == "block" for f in findings),
            "warnings": sum(1 for f in findings if f["severity"] == "warn"),
            "findings": findings}
