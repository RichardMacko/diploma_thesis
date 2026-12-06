"""The intake workflow API. The terminal (``asr repo/task ...``) and the future web UI call only
these functions; all state lives on disk, so both front-ends see the same tasks.

    add_repo -> mine_candidates -> create_task (verify + draft) -> review_data / update_draft
             -> approve | reject                     (historical mode, phase F1)
    detect_environment / environment_for             (per-revision environment, phase F2)
    create_task(describe=...) / describe_task / check_leakage_model
                                                     (issue -> changelog -> model descriptions, phase F3)
    scan -> create_task_from_finding -> review -> approve
                                                     (exploratory mode, phase F6; scan_recall measures the
                                                      scanner on known historical fixes)
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from asr.config import Environment, load_task
from asr.intake import describe, drafts, leakage, scan as scanner
from asr.intake.github import GitHub, GitHubError
from asr.intake.mining import MiningResult, mine
from asr.intake.models import INTAKE_SCHEMA, TaskSource
from asr.intake.profile import Profile, detect
from asr.intake.repos import RepoRecord, add_repo, list_repos, load_repo  # noqa: F401 (re-exported API)
from asr.intake.verify import check_environment, verify_fix
from asr.paths import layout
from asr.records import framework_revision
from asr.util import now_iso, read_json, write_json, write_text

Log = Callable[[str], None]


class IntakeError(Exception):
    pass


def _work_dir(project: str) -> Path:
    return layout().project_dir(project) / "intake"


# --- historical mode: candidates ---------------------------------------------------------------------
def mine_candidates(project: str, since: str | None = None, until: str | None = None, relevance: bool = True,
                    fetch: bool = False) -> MiningResult:
    repo = load_repo(project)
    res = mine(repo.mirror(fetch=fetch), since=since, until=until, relevance=relevance)
    write_json(_work_dir(project) / "candidates.json", res.to_dict())   # cache, git-ignored workspace
    return res


def detect_environment(project: str, rev: str = "HEAD") -> tuple[Environment, Profile]:
    """Phase F2: the environment of ``project`` at revision ``rev`` (repository overrides applied)."""
    repo = load_repo(project)
    prof = detect(repo.mirror(), rev)
    return Environment(**prof.environment(repo.env_overrides)), prof


def environment_for(project: str, buggy: str) -> tuple[Environment, Profile | None]:
    """The environment used to verify a fix whose buggy revision is ``buggy``. Detected from the
    buggy revision (never from the fix) unless the repository uses a fixed environment."""
    repo = load_repo(project)
    if repo.detects_environment:
        return detect_environment(project, buggy)
    if not repo.environment:
        raise IntakeError(f"repository {project} has no test environment: re-register it without --env-from-task "
                          "to detect it automatically")
    return Environment(**repo.environment), None


def verify_commit(project: str, commit: str, reruns: int = 3, log: Log | None = None) -> dict[str, Any]:
    repo = load_repo(project)
    mirror = repo.mirror()
    if not mirror.has_commit(commit):
        raise IntakeError(f"commit {commit} not found in the mirror of {project} (try: asr repo add ... --fetch)")
    sha = mirror.resolve(commit)
    from asr.intake.verify import first_parent
    env, prof = environment_for(project, first_parent(mirror, sha))
    return verify_fix(mirror, env, sha, _work_dir(project) / "verify" / sha[:12], reruns=reruns, log=log,
                      profile=prof.to_dict() if prof else None,
                      blockers=[b.to_dict() for b in prof.unaccepted(repo.accepted_blockers)] if prof else [])


def survey(project: str, since: str | None = None, until: str | None = None, top: int | None = None,
           reruns: int = 3, log: Log | None = None) -> Path:
    """Verify every mined candidate (no drafts). The summary is versioned evidence:
    intake/surveys/<project>-<date>.json."""
    say = log or (lambda m: None)
    res = mine_candidates(project, since, until)
    cands = res.candidates[:top] if top else res.candidates
    rows = []
    for i, c in enumerate(cands, 1):
        say(f"[{i}/{len(cands)}] {c.short} {c.subject[:70]}")
        try:
            v = verify_commit(project, c.sha, reruns=reruns, log=None)
            rows.append({"sha": c.sha, "date": c.date, "subject": c.subject, "score": c.score, "mutants": c.mutants,
                         "verdict": v["verdict"], "reason": v["reason"], "hidden_tests": v.get("hidden_tests", []),
                         "counts": v.get("counts"), "covered_by": c.covered_by})
        except Exception as exc:  # noqa: BLE001 - one broken candidate must not stop the survey
            rows.append({"sha": c.sha, "date": c.date, "subject": c.subject, "verdict": "error",
                         "reason": f"{type(exc).__name__}: {exc}"[:500]})
        say(f"    -> {rows[-1]['verdict']}: {rows[-1]['reason'][:120]}")
    verdicts: dict[str, int] = {}
    for r in rows:
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    out = layout().intake / "surveys" / f"{project}-{now_iso()[:10]}.json"
    write_json(out, {"project": project, "created": now_iso(), "framework": framework_revision(),
                     "environment_source": load_repo(project).environment_source, "reruns": reruns,
                     "mining": res.stats, "verified_candidates": len(rows), "verdicts": verdicts, "results": rows})
    return out


# --- historical mode: draft --------------------------------------------------------------------------
def _task_id(project: str, buggy: str) -> str:
    # named after the BUGGY revision (which the agent sees anyway): the task id is agent-visible,
    # so it must never contain the fix commit id
    return f"{project}-{buggy[:7]}"


def _guard_new_task(task_id: str, force: bool) -> None:
    t, o, r = drafts.task_dir(task_id), drafts.oracle_dir(task_id), drafts.record_dir(task_id) / "intake.json"
    if (t.exists() or o.exists()) and not r.exists():
        raise IntakeError(f"{task_id} exists and was not created by intake; it is never overwritten")
    if r.exists():
        status = drafts.load_record(task_id)["status"]
        if status == "ready":
            raise IntakeError(f"{task_id} is already approved (ready); it is never overwritten")
        if not force:
            raise IntakeError(f"draft {task_id} exists; use --force to re-create it")


def create_task(project: str, commit: str, task_id: str | None = None, title: str = "", report: str = "",
                hints: list[str] | None = None, hints_policy: str = "issue", split: str | None = None,
                bug_source: str = "manual", reruns: int = 3, force: bool = False,
                log: Log | None = None, describe_with: str = "auto", provider=None,
                github: GitHub | None = None) -> dict[str, Any]:
    """``describe_with``: auto (issue -> changelog -> model if a provider is given; ``manual`` when a
    title/report is passed), issue, changelog, model, manual. ``provider``: an LLM provider for the
    model description and the model-based leakage check (optional)."""
    if hints_policy not in ("issue", "oracle-files", "none"):
        raise IntakeError("hints_policy must be issue, oracle-files or none")
    if describe_with not in ("auto", "manual", *describe.SOURCES):
        raise IntakeError(f"describe_with must be auto, manual or one of {describe.SOURCES}")
    if describe_with == "auto" and (title.strip() or report.strip()):
        describe_with = "manual"
    repo = load_repo(project)
    mirror = repo.mirror()
    if not mirror.has_commit(commit):
        raise IntakeError(f"commit {commit} not found in the mirror of {project}")
    sha = mirror.resolve(commit)
    from asr.intake.verify import first_parent
    task_id = task_id or _task_id(project, first_parent(mirror, sha))
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", task_id):
        raise IntakeError(f"invalid task id {task_id!r}")
    if any(sha[:n] in task_id for n in range(7, len(sha) + 1)):
        raise IntakeError(f"task id {task_id!r} contains the fix commit id; the id is visible to the agent")
    _guard_new_task(task_id, force)
    v = verify_commit(project, sha, reruns=reruns, log=log)
    from asr.intake.mining import log_commits, oracle_fix_index
    meta = next(iter(log_commits(mirror, sha, max_count=1)), {})
    pr = re.search(r"\(#(\d+)\)\s*$", meta.get("subject", "")) or re.search(r"#(\d+)", meta.get("subject", ""))
    details = {"subject": meta.get("subject", ""), "date": meta.get("date", ""), "pr": int(pr.group(1)) if pr else None,
               "github": repo.github}
    if repo.github:
        details["commit_url"] = f"https://github.com/{repo.github}/commit/{sha}"
        if details["pr"]:
            details["pr_url"] = f"https://github.com/{repo.github}/pull/{details['pr']}"
    say = log or (lambda m: None)
    diff = mirror.diff(v["buggy_revision"], sha)
    # models see only the source side of the fix: test files would reveal the hidden tests
    src_diff = mirror.diff(v["buggy_revision"], sha, *v.get("source_files", [])) if v.get("source_files") else ""
    fix_info = {"sha": sha, "pr": details["pr"], "github": repo.github, "date": details.get("date", "")}
    added = leakage.added_identifiers(mirror, v["buggy_revision"], sha, v.get("source_files", []))
    desc_ctx = {**fix_info, "subject": meta.get("subject", ""), "body": meta.get("body", ""), "diff": src_diff,
                "added_identifiers": added,
                "failures": [f"- fails with: {n['buggy_message'] or n['buggy_kind'] or 'failure'}"
                             for n in v.get("fail_to_pass", []) if n.get("stable")][:10]}
    description = _collect_descriptions(project, task_id, describe_with, desc_ctx, mirror, v["buggy_revision"],
                                        provider, github, say)
    chosen = next((c for c in description["candidates"] if c["source"] == description["chosen"]), None)
    if chosen:
        title, report, bug_source = chosen["title"], chosen["report"], chosen["source"]
        say(f"description from {chosen['source']}" + (f" ({', '.join(chosen['redactions'])})" if chosen["redactions"] else ""))
    issue = next((c for c in description["candidates"] if c["source"] == "issue"), None)
    if issue:
        details["issue"] = issue["ref"]["issue"]
        details["issue_url"] = issue["ref"]["url"]
    files = drafts.tree_files(mirror, v["buggy_revision"])
    fix_src = v.get("source_files", [])
    if hints_policy == "oracle-files":
        hint_res = {"source_hints": [f for f in fix_src if f in set(files)],
                    "reasons": {f: "changed by the fix (policy oracle-files)" for f in fix_src}}
    elif hints_policy == "issue":
        hint_res = drafts.resolve_issue_hints(mirror, v["buggy_revision"], f"{title}\n{report}", hints or [], files)
    else:
        hint_res = {"source_hints": [], "reasons": {}}
    modified_tests = [c["new"] for c in v["changed_files"] if c["status"] == "M" and c["new"]]
    refs = drafts.reference_tests(files, hint_res["source_hints"], hints_policy, modified_tests)
    rec = {
        "schema": INTAKE_SCHEMA, "id": task_id, "mode": "historical", "status": "draft",
        "created": now_iso(), "framework": framework_revision(),
        "history": [{"status": "draft", "at": now_iso(), "note": "created by asr task create"}],
        "source": TaskSource("historical", "commit", sha, v["buggy_revision"], details).to_dict(),
        "repo": {"project": project, "url": repo.url, "github": repo.github, "environment": v["environment"],
                 "environment_source": repo.environment_source,
                 "generated_test_path": repo.tests.get("generated_test_path", "tests/test_asr_generated.py")},
        "verification": v,
        "covered_by": [t for t in oracle_fix_index().get(sha, []) if t != task_id],
        "decisions": {"title": title.strip(), "report": report.strip(), "bug_source": bug_source,
                      "hints_policy": hints_policy, "source_hints": hint_res["source_hints"],
                      "hint_reasons": hint_res["reasons"], "split": split or repo.default_split,
                      "split_reason": "given explicitly" if split else f"default split of project {project}",
                      "regression": refs["regression"], "style_reference": refs["style_reference"],
                      "reference_tests_origin": refs["origin"]},
        "fix": {"source_files": fix_src, "added_identifiers": added},
        "description": description,
    }
    write_text(drafts.record_dir(task_id) / "fix.diff", diff if len(diff) < 200_000 else
               f"(diff of {len(diff)} bytes omitted; see {details.get('commit_url', sha)})\n")
    if provider is not None and title and report:
        rec["model_leakage"] = describe.model_leakage_check(_transcript(task_id, provider), title, report, src_diff)
        say(f"model-based leakage check: {rec['model_leakage']['verdict']}")
    _refresh(rec)
    drafts.write_files(rec)
    return review_data(task_id)


def _github(project: str) -> GitHub:
    return GitHub(cache_dir=_work_dir(project) / "github")


def _transcript(task_id: str, provider):
    from asr.llm.base import Transcript
    stamp = now_iso().replace(":", "").replace("-", "")[:15]
    return Transcript(provider, drafts.record_dir(task_id) / "llm" / stamp)


def _collect_descriptions(project: str, task_id: str, how: str, ctx: dict[str, Any], mirror, buggy: str,
                          provider, github: GitHub | None, say: Log) -> dict[str, Any]:
    """Phase F3: description candidates in priority order issue -> changelog -> model."""
    out: dict[str, Any] = {"requested": how, "candidates": [], "errors": [], "chosen": None}
    if how == "manual":
        out["chosen"] = "manual"
        return out
    repo = load_repo(project)
    fix = {k: ctx.get(k) for k in ("sha", "pr", "github", "date")}
    if how in ("auto", "issue") and repo.github:
        try:
            gh = github or _github(project)
            c = describe.issue_candidate(gh, repo.github, fix, f"{ctx['subject']}\n{ctx['body']}")
            if c:
                out["candidates"].append(c)
            elif how == "issue":
                out["errors"].append("no linked issue found (closing keyword in the PR or the commit message)")
        except GitHubError as exc:
            out["errors"].append(str(exc))
            say(f"GitHub: {exc}")
    if how in ("auto", "changelog"):
        c = describe.changelog_candidate(mirror, buggy, fix)
        if c:
            out["candidates"].append(c)
        elif how == "changelog":
            out["errors"].append("the fix adds no changelog entry")
    want_model = how == "model" or (how == "auto" and not out["candidates"])
    if want_model:
        if provider is None:
            out["errors"].append("no model provider given (--provider) for a model-written description")
        else:
            c = describe.model_candidate(_transcript(task_id, provider), ctx)
            if c:
                out["candidates"].append(c)
            else:
                out["errors"].append("the model returned no usable description")
    order = {s: i for i, s in enumerate(describe.SOURCES)}
    out["candidates"].sort(key=lambda c: order[c["source"]])
    preferred = [c for c in out["candidates"] if how in ("auto", c["source"])]
    out["chosen"] = preferred[0]["source"] if preferred else None
    return out


def _refresh(rec: dict[str, Any]) -> None:
    d = rec["decisions"]
    task_text = drafts.render_task(rec)
    fix = {} if rec["mode"] == "exploratory" else {
        "sha": rec["source"]["ref"], "pr": rec["source"]["details"].get("pr"),
        "github": rec["repo"].get("github"), **rec.get("fix", {})}
    rec["leakage"] = leakage.check(d, task_text, fix)
    ml = rec.get("model_leakage")
    if ml:
        findings = rec["leakage"]["findings"]
        if ml["hash"] != describe.description_hash(d["title"], d["report"]):
            findings.append({"severity": "warn", "field": "model",
                             "message": "the model-based leakage check is stale (description edited since); "
                                        f"re-run: asr task check-leakage {rec['id']}"})
        elif ml["verdict"] in ("hint", "reveals", "error"):
            detail = "; ".join(f"\"{f.get('quote', '')[:80]}\" - {f.get('reason', '')[:120]}" for f in ml["findings"][:3])
            findings.append({"severity": "warn", "field": "model",
                             "message": f"model-based check ({ml.get('model')}): {ml['verdict']}" + (f": {detail}" if detail else "")})
        else:
            findings.append({"severity": "info", "field": "model",
                             "message": f"model-based check ({ml.get('model')}): no leakage found"})
        rec["leakage"]["warnings"] = sum(1 for f in findings if f["severity"] == "warn")


def _uncertainties(rec: dict[str, Any]) -> list[str]:
    if rec["mode"] == "exploratory":
        return _uncertainties_exploratory(rec)
    d, v, out = rec["decisions"], rec["verification"], []
    if not d["title"] or not d["report"]:
        out.append("bug description is missing (required before approval)")
    desc = rec.get("description") or {}
    if d["bug_source"] == "manual":
        out.append("bug description was written by hand")
    elif d["bug_source"] == "changelog":
        out.append("bug description derived from a changelog entry (written after the fix; check it describes the symptom)")
    elif d["bug_source"] == "model":
        out.append("bug description written by a model - check it carefully against the hidden explanation")
    for c in desc.get("candidates", []):
        if c["source"] == d["bug_source"] and c.get("redactions"):
            out.append(f"{c['source']} text was redacted automatically: {', '.join(c['redactions'])}")
    for e in desc.get("errors", []):
        out.append(f"description retrieval: {e}")
    if "model_leakage" not in rec and d["title"]:
        out.append(f"no model-based leakage check yet (asr task check-leakage {rec['id']} --provider ...)")
    if v["verdict"] not in ("verified", "verified-with-warnings"):
        out.append(f"oracle verification did not succeed: {v['verdict']} - {v['reason']}")
    elif v["verdict"] == "verified-with-warnings":
        out.append(v["reason"])
    if v.get("hidden_tests_excluded"):
        out.append(f"{len(v['hidden_tests_excluded'])} fail-to-pass test function(s) excluded (a parametrisation fails on the fix)")
    if rec["repo"]["environment_source"].startswith("task:"):
        out.append(f"environment copied from {rec['repo']['environment_source']} - not detected for this revision")
    prof = v.get("environment_profile")
    if prof:
        for w in prof.get("warnings", []):
            out.append(f"environment: {w['kind']} - {w['detail']}")
        for b in prof.get("blockers", []):
            out.append(f"environment blocker (accepted for this repository): {b['kind']} - {b['detail']}")
        out.append(f"environment detected at the buggy revision: Python {prof['python']}, install={prof['install']}, "
                   f"dependencies as of {prof['exclude_newer']}")
    if not d["regression"]:
        out.append("no regression test module selected (regression validation will be skipped)")
    if not d["source_hints"] and d["hints_policy"] != "none":
        out.append("no source hint could be derived from the description")
    if not v.get("mutants"):
        out.append("our mutation operators create no mutant in the functions the fix changed")
    if rec.get("covered_by"):
        out.append(f"the same fix is already the oracle of: {', '.join(rec['covered_by'])}")
    return out


def review_data(task_id: str) -> dict[str, Any]:
    """Everything a reviewer needs, as plain data (terminal and web UI render the same dict)."""
    rec = drafts.load_record(task_id)
    if rec["status"] == "draft" and drafts.sync_from_task_file(rec):
        _refresh(rec)
        drafts.write_files(rec)
    d, v, src = rec["decisions"], rec["verification"], rec["source"]
    blockers = []
    exploratory = rec["mode"] == "exploratory"
    if exploratory and v["verdict"] not in EXPLORATORY_OK:
        blockers.append(f"environment not usable at the scanned revision ({v['verdict']})")
    elif not exploratory and v["verdict"] not in ("verified", "verified-with-warnings"):
        blockers.append(f"oracle not verified ({v['verdict']})")
    if not d["title"] or not d["report"]:
        blockers.append("bug description missing")
    if rec["leakage"]["blocking"]:
        blockers.append("the task reveals the fix (see leakage)")
    return {
        "id": task_id, "status": rec["status"], "mode": rec["mode"], "history": rec["history"],
        "repository": {"url": rec["repo"]["url"], "github": rec["repo"].get("github"), "buggy_revision": src["parent"],
                       "fix_revision": None if exploratory else src["ref"], "fix_date": src["details"].get("date"),
                       "fix_subject": src["details"].get("subject")},
        "finding": src["details"].get("finding") if exploratory else None,
        "links": {"commit": src["details"].get("commit_url"), "pull_request": src["details"].get("pr_url"),
                  "issue": src["details"].get("issue_url")},
        "description": {"title": d["title"], "report": d["report"], "source": d["bug_source"],
                        "alternatives": [{"source": c["source"], "title": c["title"], "report": c["report"]}
                                         for c in (rec.get("description") or {}).get("candidates", [])
                                         if c["source"] != d["bug_source"]],
                        "model_leakage": rec.get("model_leakage")},
        "explanation": {"fix_scope": v.get("fix_scope", {}), "mutants": v.get("mutants", {}),
                        "hidden_tests": [{"nodeid": n["nodeid"], "category": n["category"], "buggy": n["buggy"][0] if n["buggy"] else None,
                                          "message": n["buggy_message"]} for n in v.get("fail_to_pass", [])]},
        "files": {"source_hints": d["source_hints"], "hint_reasons": d.get("hint_reasons", {}),
                  "hints_policy": d["hints_policy"], "fix_source_files": rec["fix"]["source_files"],
                  "regression": d["regression"], "style_reference": d["style_reference"],
                  "reference_tests_origin": d.get("reference_tests_origin")},
        "environment": {"settings": rec["repo"]["environment"], "source": rec["repo"]["environment_source"],
                        "profile": rec["verification"].get("environment_profile")},
        "verification": {k: v.get(k) for k in ("verdict", "reason", "counts", "full_runs", "hidden_tests",
                                                "hidden_test_files", "reruns", "log_dir", "baseline", "tests",
                                                "failing_before")},
        "split": {"value": d["split"], "reason": d.get("split_reason")},
        "uncertainties": _uncertainties(rec),
        "leakage": rec["leakage"],
        "checks": {"can_approve": rec["status"] == "draft" and not blockers, "blockers": blockers,
                   "warnings": rec["leakage"]["warnings"]},
        "paths": {"task": str(drafts.task_dir(task_id) / "task.toml"),
                  "oracle": None if exploratory else str(drafts.oracle_dir(task_id) / "oracle.toml"),
                  "record": str(drafts.record_dir(task_id) / "intake.json")},
    }


def update_draft(task_id: str, **changes: Any) -> dict[str, Any]:
    allowed = {"title", "report", "source_hints", "split", "bug_source"}
    rec = drafts.load_record(task_id)
    if rec["status"] != "draft":
        raise IntakeError(f"{task_id} is {rec['status']}; only drafts can be edited")
    drafts.sync_from_task_file(rec)
    for k, val in changes.items():
        if k not in allowed:
            raise IntakeError(f"field {k} cannot be edited here")
        if k == "split" and val not in ("development", "heldout"):
            raise IntakeError("split must be development or heldout")
        rec["decisions"][k] = val.strip() if isinstance(val, str) else val
        if k == "split":
            rec["decisions"]["split_reason"] = "chosen by the reviewer"
    _refresh(rec)
    drafts.write_files(rec)
    return review_data(task_id)


def _draft(task_id: str) -> dict[str, Any]:
    rec = drafts.load_record(task_id)
    if rec["status"] != "draft":
        raise IntakeError(f"{task_id} is {rec['status']}; only drafts can be edited")
    drafts.sync_from_task_file(rec)
    return rec


def _fix_context(rec: dict[str, Any]) -> tuple[dict[str, Any], Any]:
    if rec["mode"] == "exploratory":
        raise IntakeError(f"{rec['id']} is an exploratory task: there is no fix to describe or check against")
    project = rec["repo"]["project"]
    mirror = load_repo(project).mirror()
    src, v = rec["source"], rec["verification"]
    from asr.intake.mining import log_commits
    meta = next(iter(log_commits(mirror, src["ref"], max_count=1)), {})
    ctx = {"sha": src["ref"], "pr": src["details"].get("pr"), "github": rec["repo"].get("github"),
           "date": src["details"].get("date", ""),
           "subject": meta.get("subject", ""), "body": meta.get("body", ""),
           "diff": mirror.diff(src["parent"], src["ref"], *rec["fix"]["source_files"]) if rec["fix"]["source_files"] else "",
           "added_identifiers": rec["fix"].get("added_identifiers", []),
           "failures": [f"- fails with: {n['buggy_message'] or n['buggy_kind'] or 'failure'}"
                        for n in v.get("fail_to_pass", []) if n.get("stable")][:10]}
    return ctx, mirror


def describe_task(task_id: str, source: str, provider=None, github: GitHub | None = None,
                  log: Log | None = None) -> dict[str, Any]:
    """(Re)generate the description of a draft from ``source`` (issue, changelog, model) and use it."""
    if source not in describe.SOURCES:
        raise IntakeError(f"source must be one of {describe.SOURCES}")
    rec = _draft(task_id)
    ctx, mirror = _fix_context(rec)
    got = _collect_descriptions(rec["repo"]["project"], task_id, source, ctx, mirror, rec["source"]["parent"],
                                provider, github, log or (lambda m: None))
    old = rec.get("description") or {"candidates": [], "errors": []}
    cands = [c for c in old.get("candidates", []) if c["source"] != source] + got["candidates"]
    rec["description"] = {**old, "candidates": cands, "errors": got["errors"], "chosen": got["chosen"] or old.get("chosen")}
    new = next((c for c in got["candidates"] if c["source"] == source), None)
    if new is None:
        drafts.write_files(rec)
        raise IntakeError(f"no description from {source}: " + "; ".join(got["errors"] or ["nothing found"]))
    d = rec["decisions"]
    d.update(title=new["title"], report=new["report"], bug_source=source)
    if new["source"] == "issue":
        rec["source"]["details"].update(issue=new["ref"]["issue"], issue_url=new["ref"]["url"])
    _refresh(rec)
    drafts.write_files(rec)
    return review_data(task_id)


def use_description(task_id: str, source: str) -> dict[str, Any]:
    """Switch a draft to an already retrieved description candidate."""
    rec = _draft(task_id)
    cand = next((c for c in (rec.get("description") or {}).get("candidates", []) if c["source"] == source), None)
    if cand is None:
        raise IntakeError(f"no {source} description was retrieved for {task_id}")
    rec["decisions"].update(title=cand["title"], report=cand["report"], bug_source=source)
    _refresh(rec)
    drafts.write_files(rec)
    return review_data(task_id)


def check_leakage_model(task_id: str, provider) -> dict[str, Any]:
    """Run (or re-run) the model-based leakage check on the current description of a draft."""
    rec = _draft(task_id)
    d = rec["decisions"]
    if not d["title"] or not d["report"]:
        raise IntakeError("the draft has no description to check")
    ctx, _ = _fix_context(rec)
    rec["model_leakage"] = describe.model_leakage_check(_transcript(task_id, provider), d["title"], d["report"],
                                                        ctx["diff"])
    _refresh(rec)
    drafts.write_files(rec)
    return review_data(task_id)


def approve(task_id: str, acknowledge_warnings: bool = False, note: str = "", review_text: str = "") -> dict[str, Any]:
    data = review_data(task_id)          # also syncs hand edits and re-runs the leakage check
    if data["status"] != "draft":
        raise IntakeError(f"{task_id} is {data['status']}, not a draft")
    if data["checks"]["blockers"]:
        raise IntakeError("cannot approve: " + "; ".join(data["checks"]["blockers"]))
    if data["checks"]["warnings"] and not acknowledge_warnings:
        raise IntakeError(f"{data['checks']['warnings']} leakage warning(s) must be acknowledged")
    from asr.evaluation.oracle import load_oracle  # curator side may read the oracle
    if data["mode"] == "historical" and load_oracle(task_id) is None:
        raise IntakeError("the task has no oracle file")
    rec = drafts.load_record(task_id)
    rec["status"] = "ready"
    rec["history"].append({"status": "ready", "at": now_iso(), "note": note or "approved by reviewer",
                           "acknowledged_warnings": [f["message"] for f in rec["leakage"]["findings"]
                                                     if f["severity"] == "warn"]})
    drafts.write_files(rec)
    load_task(drafts.task_dir(task_id))  # the approved file must load as a valid task
    if review_text:
        write_text(drafts.record_dir(task_id) / "review.md", review_text)
    return review_data(task_id)


def reject(task_id: str, reason: str) -> dict[str, Any]:
    rec = drafts.load_record(task_id)
    if rec["status"] == "ready":
        raise IntakeError(f"{task_id} is already approved")
    rec["status"] = "rejected"
    rec["history"].append({"status": "rejected", "at": now_iso(), "note": reason})
    drafts.write_files(rec)
    return review_data(task_id)


def intake_tasks() -> list[dict[str, Any]]:
    root = layout().intake / "tasks"
    out = []
    for p in sorted(root.glob("*/intake.json")) if root.exists() else []:
        rec = drafts.load_record(p.parent.name)
        out.append({"id": rec["id"], "status": rec["status"], "mode": rec["mode"],
                    "verdict": rec["verification"]["verdict"], "fix": rec["source"]["ref"][:10],
                    "subject": rec["source"]["details"].get("subject", "")})
    return out


# --- exploratory mode (phase F6) ------------------------------------------------------------------------
EXPLORATORY_OK = ("environment-ok", "no-tests")

RULE_EXPLANATION = {
    "unshielded-cleanup-await": "If the task is cancelled (or times out) while this cleanup awaits, the cleanup "
                                "is interrupted and the resource may be left open, locked or half-released.",
    "cleanup-after-await": "If the task is cancelled at the earlier await, the cleanup call is never reached "
                           "and the resource may leak.",
    "state-restore-after-await": "If the task is cancelled at the await, the attribute keeps its intermediate "
                                 "value and the object may be left in an inconsistent state.",
    "swallowed-cancellation": "Catching cancellation without re-raising it can make a cancelled task keep "
                              "running, or hide the cancellation from the caller.",
    "interruptible-cleanup-method": "If the caller is cancelled (or times out) while this cleanup runs, the "
                                    "cleanup is abandoned half-way and the resource may be left open or partly removed.",
}


def _scan_path(project: str, revision: str) -> Path:
    return layout().intake / "scans" / f"{project}-{revision[:12]}.json"


def scan(project: str, revision: str | None = None, files: list[str] | None = None,
         save: bool = True) -> dict[str, Any]:
    """Statically scan ``revision`` (default: the mirror's HEAD) for suspected interruption-safety
    problems. Nothing is executed. The result is stored in ``intake/scans/`` (small, versioned)."""
    repo = load_repo(project)
    mirror = repo.mirror()
    rev = revision or "HEAD"
    if not mirror.has_commit(rev):
        raise IntakeError(f"revision {rev} not found in the mirror of {project}")
    res = scanner.scan_revision(mirror, rev, files)
    from asr.intake.mining import log_commits
    meta = next(iter(log_commits(mirror, res["revision"], max_count=1)), {})
    out = {"project": project, "created": now_iso(), "framework": framework_revision(),
           "revision_date": meta.get("date", ""), **res}
    if files is not None:
        out["files"] = files
    if save:
        write_json(_scan_path(project, res["revision"]), out)
    return out


def scans(project: str) -> list[dict[str, Any]]:
    root = layout().intake / "scans"
    out = []
    for p in sorted(root.glob(f"{project}-*.json")) if root.exists() else []:
        d = read_json(p, {})
        out.append({"revision": d.get("revision"), "created": d.get("created"), "findings": len(d.get("findings", [])),
                    "counts": d.get("counts", {}), "file": p.name})
    return sorted(out, key=lambda s: s["created"] or "", reverse=True)


def load_scan(project: str, revision: str | None = None) -> dict[str, Any]:
    """The stored scan of ``revision`` (any unique prefix), or the most recent scan of the project."""
    listed = scans(project)
    if revision:
        listed = [s for s in listed if s["revision"].startswith(revision)]
    if not listed:
        raise IntakeError(f"no stored scan of {project}" + (f" at {revision}" if revision else "")
                          + f"; run: asr repo scan {project}")
    return read_json(layout().intake / "scans" / listed[0]["file"])


def find_finding(project: str, finding_id: str, revision: str | None = None) -> dict[str, Any]:
    for s in ([load_scan(project, revision)] if revision else
              [read_json(layout().intake / "scans" / x["file"]) for x in scans(project)]):
        for f in s["findings"]:
            if f["id"] == finding_id:
                return f
    raise IntakeError(f"finding {finding_id} not found in the stored scans of {project}")


def scan_recall(project: str, fixes: list[str] | None = None, save: bool = True) -> dict[str, Any]:
    """Measure the scanner on known fixes: every fix that is the oracle of a task, plus every verified
    candidate of the project's surveys (or the ``fixes`` given)."""
    repo = load_repo(project)
    mirror = repo.mirror()
    if fixes is None:
        from asr.intake.mining import oracle_fix_index
        fixes = [sha for sha in oracle_fix_index() if mirror.has_commit(sha)]
        for p in sorted((layout().intake / "surveys").glob(f"{project}-*.json")):
            fixes += [r["sha"] for r in read_json(p, {}).get("results", [])
                      if r.get("verdict") in ("verified", "verified-with-warnings")]
        fixes = list(dict.fromkeys(mirror.resolve(f) for f in fixes))
    res = {"project": project, "created": now_iso(), "framework": framework_revision(),
           "rules_version": scanner.RULES_VERSION, "rules": scanner.RULES, **scanner.recall(mirror, fixes)}
    if save:
        write_json(layout().intake / "validation" / f"f6-scan-recall-{project}-{now_iso()[:10]}.json", res)
    return res


def _finding_description(f: dict[str, Any]) -> tuple[str, str]:
    title = f"Suspected interruption-safety problem in {f['function']}()"
    report = (f"Exploratory task: static analysis of this revision flagged a possible interruption-safety "
              f"problem. It has NOT been confirmed.\n\n"
              f"Location: {f['file']}, {f['function']}() (line {f['line']}): `{f['statement']}`\n"
              f"Suspicion: {f['description']}. {RULE_EXPLANATION.get(f['rule'], '')}\n\n"
              "If the problem is real, write a test that fails because of it at this revision, and repair the code. "
              "If it cannot be reproduced, the finding is recorded as unconfirmed.")
    return title, report


def create_task_from_finding(project: str, finding_id: str, revision: str | None = None, task_id: str | None = None,
                             split: str | None = None, force: bool = False, check_env: bool = True,
                             log: Log | None = None, **_ignored: Any) -> dict[str, Any]:
    """Draft an exploratory task from a stored finding. There is no oracle: the environment is checked
    by running the reference test module(s) of the suspected file once at the scanned revision."""
    repo = load_repo(project)
    mirror = repo.mirror()
    f = find_finding(project, finding_id, revision)
    rev = f["revision"]
    task_id = task_id or f"{project}-{rev[:7]}-{finding_id[1:7]}"
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", task_id):
        raise IntakeError(f"invalid task id {task_id!r}")
    _guard_new_task(task_id, force)
    say = log or (lambda m: None)
    files = drafts.tree_files(mirror, rev)
    hints = [f["file"]] if f["file"] in set(files) else []
    refs = drafts.reference_tests(files, hints, "finding", [])
    env, prof = environment_for(project, rev)
    if check_env:
        v = check_environment(mirror, env, rev, refs["regression"], _work_dir(project) / "explore" / task_id, log=say,
                              profile=prof.to_dict() if prof else None,
                              blockers=[b.to_dict() for b in prof.unaccepted(repo.accepted_blockers)] if prof else [])
    else:
        v = {"revision": rev, "verdict": "no-tests", "reason": "environment check skipped on request",
             "environment": dict(env.__dict__), "tests": refs["regression"],
             **({"environment_profile": prof.to_dict()} if prof else {})}
    title, report = _finding_description(f)
    details = {"finding": f, "subject": f"{f['rule']}: {f['function']}", "date": "",
               "scan": f"intake/scans/{_scan_path(project, rev).name}", "github": repo.github}
    rec = {
        "schema": INTAKE_SCHEMA, "id": task_id, "mode": "exploratory", "status": "draft",
        "created": now_iso(), "framework": framework_revision(),
        "history": [{"status": "draft", "at": now_iso(), "note": f"created from finding {finding_id}"}],
        "source": TaskSource("exploratory", "finding", finding_id, rev, details).to_dict(),
        "repo": {"project": project, "url": repo.url, "github": repo.github, "environment": dict(env.__dict__),
                 "environment_source": repo.environment_source,
                 "generated_test_path": repo.tests.get("generated_test_path", "tests/test_asr_generated.py")},
        "verification": v,
        "covered_by": [],
        "decisions": {"title": title, "report": report, "bug_source": "finding", "hints_policy": "finding",
                      "source_hints": hints, "hint_reasons": {h: f"location of finding {finding_id}" for h in hints},
                      "split": split or repo.default_split,
                      "split_reason": "given explicitly" if split else f"default split of project {project}",
                      "regression": refs["regression"], "style_reference": refs["style_reference"],
                      "reference_tests_origin": refs["origin"]},
        "fix": {"source_files": [], "added_identifiers": []},
        "description": {"candidates": [], "errors": [], "chosen": "finding"},
    }
    _refresh(rec)
    drafts.write_files(rec)
    say(f"exploratory draft {task_id} created ({v['verdict']})")
    return review_data(task_id)


def _uncertainties_exploratory(rec: dict[str, Any]) -> list[str]:
    d, v = rec["decisions"], rec["verification"]
    f = rec["source"]["details"].get("finding", {})
    out = ["exploratory task: there is no oracle; the experiment outcome is 'confirmed' only if the agent's test "
           "fails stably at this revision, and a confirmation still needs human judgement",
           f"finding confidence: {f.get('confidence', 'unknown')} (rule {f.get('rule')})"]
    if not d["title"] or not d["report"]:
        out.append("bug description is missing (required before approval)")
    if v["verdict"] == "no-tests":
        out.append(v["reason"])
    elif v["verdict"] not in EXPLORATORY_OK:
        out.append(f"environment check failed: {v['verdict']} - {v['reason']}")
    if v.get("failing_before"):
        out.append(f"{len(v['failing_before'])} reference test(s) already fail at the scanned revision")
    prof = v.get("environment_profile")
    if prof:
        for w in prof.get("warnings", []):
            out.append(f"environment: {w['kind']} - {w['detail']}")
        out.append(f"environment detected at the scanned revision: Python {prof['python']}, install={prof['install']}, "
                   f"dependencies as of {prof['exclude_newer']}")
    return out
