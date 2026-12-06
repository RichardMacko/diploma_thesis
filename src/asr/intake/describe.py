"""Intake phase F3: bug descriptions for historical tasks, and a model-based leakage check.

Sources, in order of preference (the curator always reviews and may edit the result):

1. **issue**: the GitHub issue the fix declares as fixed (closing keyword in the PR body or the
   commit message, or an issue URL). Issues are written before the fix, by a user who saw the
   symptom - the most realistic bug report. The PR body itself is never used: it describes the fix.
2. **changelog**: the changelog entry added by the fix commit ("Fixed X when Y"), turned into
   a short report.
3. **model**: a language model writes the report from the symptoms (the hidden tests' failures on
   the buggy revision), the commit message and the fix diff, with explicit instructions to describe
   only observable behaviour.

Every candidate is redacted automatically: the fix commit id and the fix PR reference/URL are
removed (the deterministic leakage check would block them anyway). The issue number and URL are
kept curator-side (``links``) and never written into the agent-visible report: from the issue
the agent could find the fixing PR.

The model-based leakage check asks a model whether a description reveals the fix (location,
mechanism or the fix's own identifiers). Its verdict is tied to a hash of the description and
becomes stale when the text changes.
"""
from __future__ import annotations

import re
from typing import Any

from asr.intake.github import GitHub, GitHubError, linked_issues
from asr.intake.mining import is_changelog
from asr.llm.base import Transcript
from asr.llm.parsing import extract_json
from asr.util import git, sha256_text
from asr.workspace.mirror import Mirror

SOURCES = ("issue", "changelog", "model")
MAX_ISSUE_CHARS = 6000
MAX_DIFF_CHARS = 12000


# --- redaction ---------------------------------------------------------------------------------------
def redact(text: str, fix: dict[str, Any]) -> tuple[str, list[str]]:
    """Remove the fix commit id and the fix PR reference from fetched text."""
    notes: list[str] = []
    out = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    sha = fix.get("sha") or ""
    if sha:
        pat = re.compile(rf"\b{re.escape(sha[:7])}[0-9a-f]{{0,33}}\b")
        if pat.search(out):
            out = pat.sub("[commit]", out)
            notes.append("fix commit id removed")
    pr, slug = fix.get("pr"), fix.get("github")
    if pr:
        before = out
        if slug:
            out = re.sub(rf"`?#{pr}\s*<https?://github\.com/{re.escape(slug)}/pull/{pr}/?>`?_*", "", out)
        out = re.sub(rf"https?://github\.com/[\w.-]+/[\w.-]+/pull/{pr}\b/?", "", out)
        out = re.sub(rf"\s*\((?:PR\s*)?#{pr}\)", "", out)
        out = re.sub(rf"(?<![\w/])#{pr}\b", "", out)
        out = re.sub(r"\(\s*[;,]\s*", "(", out)
        if out != before:
            notes.append(f"reference to the fix PR #{pr} removed")
    # contributor credits of changelog entries: "(PR by @a, @b and @c)", "; PR by @a"
    credits = re.sub(r"\s*\(\s*PR by @[^)]*\)|[;,]\s*PR by @[^)\n]*(?=\))", "", out)
    if credits != out:
        out = credits
        notes.append("contributor credits removed")
    out = re.sub(r"\s+\(\s*\)", "", out)          # empty parentheses left by a removed reference (not foo())
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"[ \t]+\n", "\n", out)
    return out.strip(), notes


def _strip_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", (text or "").replace("\r\n", "\n"), flags=re.S)


def _clean_issue_body(body: str) -> str:
    body = _strip_comments(body)        # issue-template comments
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    if len(body) > MAX_ISSUE_CHARS:
        body = body[:MAX_ISSUE_CHARS].rstrip() + "\n\n[...]"
    return body


# --- sources -----------------------------------------------------------------------------------------
def issue_candidate(gh: GitHub, slug: str, fix: dict[str, Any], commit_message: str) -> dict[str, Any] | None:
    """The issue the fix closes. ``fix``: sha, pr, github."""
    texts = [commit_message]
    pr_number = fix.get("pr")
    pr = gh.pull(slug, pr_number) if pr_number else None
    if pr is None and fix.get("sha"):
        pulls = gh.commit_pulls(slug, fix["sha"])
        pr = pulls[0] if pulls else None
        if pr and not pr_number:
            fix = {**fix, "pr": pr.get("number")}
    if pr:
        texts.append(pr.get("body") or "")
    # PR templates often contain an example "Fixes #123" inside an HTML comment
    numbers = [n for n in linked_issues(_strip_comments("\n".join(texts)), slug) if n != fix.get("pr")]
    skipped = []
    for n in numbers:
        issue = gh.issue(slug, n)
        if not issue or issue.get("pull_request"):
            continue                    # a PR, not an issue
        closed, fixed_on = (issue.get("closed_at") or "")[:10], (fix.get("date") or "")[:10]
        if closed and fixed_on and closed < _day_before(fixed_on):
            skipped.append(n)           # closed long before this fix: not the issue it fixes
            continue
        title, t_notes = redact(issue.get("title", ""), fix)
        report, r_notes = redact(_clean_issue_body(issue.get("body") or ""), fix)
        if not report:
            report = title
        return {"source": "issue", "title": title, "report": report, "redactions": t_notes + r_notes,
                "ref": {"issue": n, "url": issue.get("html_url"), "pr": fix.get("pr"), "skipped_issues": skipped,
                        "labels": [lab.get("name") for lab in issue.get("labels", []) if isinstance(lab, dict)]}}
    return None


def _day_before(day: str) -> str:
    import datetime as dt
    return (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()


_ENTRY_START = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")


def changelog_entries(mirror: Mirror, parent: str, fix: str) -> list[dict[str, str]]:
    """Entries (bullet items) the fix added to changelog files."""
    files = [f for f in git("-c", "core.quotepath=false", "--git-dir", str(mirror.path), "diff", "--name-only",
                            parent, fix).splitlines() if is_changelog(f)]
    entries = []
    for f in files:
        diff = git("--git-dir", str(mirror.path), "diff", "-U0", parent, fix, "--", f)
        added = [l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
        current: list[str] = []
        for line in added + [""]:
            if _ENTRY_START.match(line) or not line.strip():
                if current:
                    entries.append({"file": f, "text": " ".join(s.strip() for s in current)})
                current = [_ENTRY_START.sub("", line)] if line.strip() else []
            elif current:
                current.append(line)
            elif line.strip() and not re.match(r"^[=~^#-]{3,}|^\*\*|^#", line.strip()):
                current = [line]
    return [e for e in entries if len(e["text"]) > 10]


def _rst_to_text(s: str) -> str:
    s = re.sub(r"`([^`<]+?)\s*<[^>]+>`_+", r"\1", s)       # `text <url>`_
    s = re.sub(r":\w+:`~?([^`]+)`", r"\1", s)              # :meth:`x`
    s = s.replace("``", "`")
    return re.sub(r"\s{2,}", " ", s).strip()


def changelog_candidate(mirror: Mirror, parent: str, fix: dict[str, Any]) -> dict[str, Any] | None:
    entries = changelog_entries(mirror, parent, fix["sha"])
    if not entries:
        return None
    texts, notes = [], []
    for e in entries:
        t, n = redact(_rst_to_text(e["text"]), fix)
        if t:
            texts.append(t)
            notes += n
    if not texts:
        return None
    main = texts[0].rstrip(".")
    title = re.sub(r"^(?:fixed|fix|fixes|resolved|corrected)\s+(?:an?\s+|the\s+)?(?:issue|bug|problem)?\s*"
                   r"(?:where|with|in|that|causing)?\s*", "", main, flags=re.I).strip() or main
    title = title[:1].upper() + title[1:]
    report = ("The project's changelog for the release that addresses this problem describes it as:\n\n"
              + "\n".join(f"- {t}" for t in texts)
              + "\n\nReproduce the problem described above; the expected behaviour is that it does not occur.")
    return {"source": "changelog", "title": title[:200], "report": report, "redactions": sorted(set(notes)),
            "ref": {"files": sorted({e["file"] for e in entries})}}


DESCRIBE_SYSTEM = """You write realistic bug reports for a software-repair research benchmark.
A repair agent will receive ONLY your report and the buggy source code. It must find and fix the bug
itself, so the report must describe the problem the way a user would have reported it BEFORE any fix
existed:
- what is called, under which conditions (e.g. cancellation, timeouts, closing during an operation),
  what happens, and what is expected instead;
- a short reproduction sketch in prose or a few lines of code is welcome.
You must NOT reveal the fix: no cause analysis, no description of the change, no names of functions,
variables or keywords that the fix introduced (a list of them is given), no commit ids, pull request or
issue numbers, no names of the tests that verify the fix.
Answer with JSON only: {"title": "<one line>", "report": "<several sentences>"}"""

LEAKAGE_SYSTEM = """You audit bug reports of a software-repair benchmark for leakage of the solution.
You are given the historical fix (diff) and the bug report the repair agent will see. Judge whether the
report reveals HOW to fix the bug beyond describing the observable problem: the exact location of the
change, the mechanism of the fix (e.g. "wrap X in a shielded scope", "add a finally block"), or
identifiers that only exist in the fixed code. Naming the public API that misbehaves is NOT leakage.
Answer with JSON only:
{"verdict": "none" | "hint" | "reveals", "findings": [{"quote": "<text from the report>", "reason": "<why>"}]}"""


def model_candidate(transcript: Transcript, context: dict[str, Any]) -> dict[str, Any] | None:
    """``context``: subject, body, changelog, issue_title, issue_body, failures, diff, added_identifiers."""
    parts = [f"Commit message (of the fix; do not quote it):\n{context.get('subject', '')}\n{context.get('body', '')}"]
    if context.get("changelog"):
        parts.append("Changelog entry:\n" + context["changelog"])
    if context.get("issue_title"):
        parts.append(f"Original issue:\n{context['issue_title']}\n{context.get('issue_body', '')}")
    if context.get("failures"):
        parts.append("Observed symptoms - tests that fail on the buggy revision and pass after the fix "
                     "(names are confidential, use only the behaviour):\n" + "\n".join(context["failures"]))
    parts.append("Identifiers introduced by the fix (must not appear in the report): "
                 + (", ".join(context.get("added_identifiers", [])) or "none"))
    parts.append("Source diff of the fix (for your understanding only; never describe it):\n"
                 + context.get("diff", "")[:MAX_DIFF_CHARS])
    resp = transcript.complete(DESCRIBE_SYSTEM, "\n\n".join(parts), "describe-bug")
    try:
        data = extract_json(resp.text)
    except ValueError:
        return None
    if not isinstance(data, dict) or not data.get("title") or not data.get("report"):
        return None
    fix = {"sha": context.get("sha"), "pr": context.get("pr"), "github": context.get("github")}
    title, n1 = redact(str(data["title"]), fix)
    report, n2 = redact(str(data["report"]), fix)
    return {"source": "model", "title": title, "report": report, "redactions": n1 + n2,
            "ref": {"provider": resp.provider, "model": resp.model}}


def description_hash(title: str, report: str) -> str:
    norm = lambda s: "\n".join(l.rstrip() for l in (s or "").replace("\r\n", "\n").strip().splitlines())  # noqa: E731
    return sha256_text(f"{norm(title)}\n{norm(report)}")[:16]


def model_leakage_check(transcript: Transcript, title: str, report: str, diff: str) -> dict[str, Any]:
    prompt = (f"Historical fix (diff):\n{diff[:MAX_DIFF_CHARS]}\n\nBug report shown to the agent:\n"
              f"Title: {title}\n\n{report}")
    resp = transcript.complete(LEAKAGE_SYSTEM, prompt, "check-leakage")
    try:
        data = extract_json(resp.text)
    except ValueError:
        data = None
    verdict = data.get("verdict") if isinstance(data, dict) else None
    if verdict not in ("none", "hint", "reveals"):
        return {"verdict": "error", "findings": [], "hash": description_hash(title, report),
                "model": resp.model, "note": "the model's answer could not be parsed"}
    findings = [f for f in data.get("findings", []) if isinstance(f, dict)]
    return {"verdict": verdict, "findings": findings[:10], "hash": description_hash(title, report),
            "model": resp.model}


__all__ = ["SOURCES", "GitHubError", "redact", "issue_candidate", "changelog_candidate", "changelog_entries",
           "model_candidate", "model_leakage_check", "description_hash"]
