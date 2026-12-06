"""Intake phase F5: HTTP API for the web wizard. Thin layer over :mod:`asr.intake.service` - the
same functions the terminal uses, so both front-ends see the same tasks and the same checks.

Curator side: these endpoints show hidden data (fix revision, hidden tests). The server binds to
127.0.0.1 only. Long operations (cloning, Docker verification, model calls) run as background
jobs whose log is polled by the page.
"""
from __future__ import annotations

import re
import threading
import traceback
import uuid
from typing import Any, Callable

from asr.intake import service, terminal
from asr.util import now_iso

PROJECT = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
TASK = re.compile(r"^[a-z0-9][a-z0-9._-]{0,99}$")
COMMIT = re.compile(r"^[0-9a-fA-F]{4,40}$")
REV = re.compile(r"^[A-Za-z0-9_.~^/-]{1,100}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FINDING = re.compile(r"^f[0-9a-f]{10}$")
URL = re.compile(r"^(https://[\w.-]+/[\w.\-/]+?(\.git)?|git@[\w.-]+:[\w.\-/]+?(\.git)?)$")
PROVIDERS = ("claude-code", "anthropic")
SOURCES = ("issue", "changelog", "model")

_JOBS: dict[str, dict[str, Any]] = {}
_LOCK = threading.Lock()


def _check(value: Any, pattern: re.Pattern, what: str) -> str:
    s = str(value or "").strip()
    if not pattern.match(s):
        raise ValueError(f"invalid {what}: {s[:60]!r}")
    return s


def _provider(body: dict[str, Any]):
    name = body.get("provider") or None
    if not name:
        return None
    if name not in PROVIDERS:
        raise ValueError(f"provider must be one of {PROVIDERS}")
    model = str(body.get("model") or "").strip() or None
    if model and not re.fullmatch(r"[A-Za-z0-9.\-_]+", model):
        raise ValueError("invalid model name")
    from asr.llm.base import make_provider
    return make_provider(name, model)


# --- background jobs ---------------------------------------------------------------------------------
def start_job(kind: str, fn: Callable[[Callable[[str], None]], Any], target: str | None = None) -> str:
    jid = uuid.uuid4().hex[:12]
    job = {"id": jid, "kind": kind, "target": target, "status": "running", "started": now_iso(), "log": [],
           "result": None, "error": None}

    def log(msg: str) -> None:
        with _LOCK:
            job["log"].append(str(msg))

    def work() -> None:
        try:
            res = fn(log)
            with _LOCK:
                job.update(status="done", result=res, finished=now_iso())
        except (service.IntakeError, ValueError, FileNotFoundError) as exc:
            with _LOCK:
                job.update(status="error", error=str(exc), finished=now_iso())
        except Exception as exc:  # noqa: BLE001 - reported to the page, never swallowed silently
            with _LOCK:
                job["log"].append(traceback.format_exc()[-2000:])
                job.update(status="error", error=f"{type(exc).__name__}: {exc}", finished=now_iso())

    with _LOCK:
        _JOBS[jid] = job
    threading.Thread(target=work, name=f"intake-{kind}-{jid}", daemon=True).start()
    return jid


def job(jid: str, after: int = 0) -> dict[str, Any] | None:
    with _LOCK:
        j = _JOBS.get(jid)
        if j is None:
            return None
        return {**j, "log": j["log"][after:], "log_total": len(j["log"])}


def jobs() -> list[dict[str, Any]]:
    with _LOCK:
        return [{k: v for k, v in j.items() if k not in ("log", "result")} for j in _JOBS.values()][::-1]


# --- read ---------------------------------------------------------------------------------------------
def repos() -> list[dict[str, Any]]:
    return [{"project": r.project, "url": r.url, "github": r.github, "default_split": r.default_split,
             "environment_source": r.environment_source, "accepted_blockers": r.accepted_blockers,
             "env_overrides": r.env_overrides, "added": r.added} for r in service.list_repos()]


def environment(project: str, rev: str = "HEAD") -> dict[str, Any]:
    project = _check(project, PROJECT, "project")
    env, prof = service.detect_environment(project, _check(rev, REV, "revision"))
    return {"environment": env.__dict__, "profile": prof.to_dict()}


def candidates(project: str, since: str | None = None, relevance: bool = True) -> dict[str, Any]:
    project = _check(project, PROJECT, "project")
    if since:
        since = _check(since, DATE, "date (YYYY-MM-DD)")
    return service.mine_candidates(project, since=since, relevance=relevance).to_dict()


def scans(project: str) -> dict[str, Any]:
    """Stored scans of a project and the findings of the most recent one (exploratory mode, F6)."""
    project = _check(project, PROJECT, "project")
    listed = service.scans(project)
    latest = service.load_scan(project, listed[0]["revision"]) if listed else None
    return {"scans": listed, "latest": latest}


def tasks() -> list[dict[str, Any]]:
    return service.intake_tasks()


def review(task_id: str) -> dict[str, Any]:
    return service.review_data(_check(task_id, TASK, "task id"))


# --- actions --------------------------------------------------------------------------------------------
def add_repo(body: dict[str, Any]) -> str:
    url = _check(body.get("url"), URL, "repository URL (https://... or git@...)")
    split = body.get("split") or None
    if split not in (None, "development", "heldout"):
        raise ValueError("split must be development or heldout")
    blockers = [b for b in (body.get("accept_blockers") or []) if isinstance(b, str)]

    def run(log):
        log(f"registering {url} (cloning the mirror may take a while)")
        r = service.add_repo(url, default_split=split, accept_blockers=blockers or None,
                             detect_env=bool(body.get("detect_env")))
        log(f"registered {r.project}; environment: {r.environment_source}")
        return {"project": r.project}
    return start_job("add-repo", run)


def create_task(body: dict[str, Any]) -> str:
    project = _check(body.get("project"), PROJECT, "project")
    commit = _check(body.get("commit"), COMMIT, "commit")
    hints_policy = body.get("hints_policy") or "issue"
    if hints_policy not in ("issue", "oracle-files", "none"):
        raise ValueError("hints_policy must be issue, oracle-files or none")
    describe_with = body.get("describe") or "auto"
    if describe_with not in ("auto", "manual", *SOURCES):
        raise ValueError("describe must be auto, manual, issue, changelog or model")
    split = body.get("split") or None
    if split not in (None, "development", "heldout"):
        raise ValueError("split must be development or heldout")
    reruns = int(body.get("reruns") or 3)
    if not 1 <= reruns <= 10:
        raise ValueError("reruns must be between 1 and 10")
    task_id = _check(body["task_id"], TASK, "task id") if body.get("task_id") else None
    provider = _provider(body)

    def run(log):
        data = service.create_task(project, commit, task_id=task_id, title=str(body.get("title") or ""),
                                   report=str(body.get("report") or ""), hints_policy=hints_policy, split=split,
                                   reruns=reruns, force=bool(body.get("force")), log=log,
                                   describe_with=describe_with, provider=provider)
        return {"task": data["id"]}
    return start_job("create-task", run, target=f"{project}@{commit}")


def scan(project: str, body: dict[str, Any]) -> dict[str, Any]:
    """Static only (no execution) and fast enough to answer synchronously."""
    project = _check(project, PROJECT, "project")
    rev = _check(body["rev"], REV, "revision") if body.get("rev") else None
    return service.scan(project, rev)


def create_from_finding(body: dict[str, Any]) -> str:
    project = _check(body.get("project"), PROJECT, "project")
    finding = _check(body.get("finding"), FINDING, "finding id")
    rev = _check(body["rev"], COMMIT, "revision") if body.get("rev") else None
    split = body.get("split") or None
    if split not in (None, "development", "heldout"):
        raise ValueError("split must be development or heldout")
    task_id = _check(body["task_id"], TASK, "task id") if body.get("task_id") else None

    def run(log):
        data = service.create_task_from_finding(project, finding, revision=rev, task_id=task_id, split=split,
                                                force=bool(body.get("force")), log=log)
        return {"task": data["id"]}
    return start_job("from-finding", run, target=f"{project}:{finding}")


def verify(body: dict[str, Any]) -> str:
    project = _check(body.get("project"), PROJECT, "project")
    commit = _check(body.get("commit"), COMMIT, "commit")

    def run(log):
        v = service.verify_commit(project, commit, reruns=int(body.get("reruns") or 3), log=log)
        return {k: v.get(k) for k in ("verdict", "reason", "hidden_tests", "counts", "buggy_revision")}
    return start_job("verify", run, target=f"{project}@{commit}")


def update(task_id: str, body: dict[str, Any]) -> dict[str, Any]:
    task_id = _check(task_id, TASK, "task id")
    changes = {k: body[k] for k in ("title", "report", "split") if k in body}
    if "source_hints" in body:
        hints = body["source_hints"]
        if isinstance(hints, str):
            hints = [h.strip() for h in hints.split(",") if h.strip()]
        if not isinstance(hints, list) or not all(isinstance(h, str) for h in hints):
            raise ValueError("source_hints must be a list of paths")
        changes["source_hints"] = hints
    if changes.get("title") is not None or changes.get("report") is not None:
        changes["bug_source"] = "manual"
    return service.update_draft(task_id, **changes)


def use_description(task_id: str, body: dict[str, Any]) -> dict[str, Any]:
    src = body.get("source")
    if src not in SOURCES:
        raise ValueError(f"source must be one of {SOURCES}")
    return service.use_description(_check(task_id, TASK, "task id"), src)


def describe(task_id: str, body: dict[str, Any]) -> str:
    task_id = _check(task_id, TASK, "task id")
    src = body.get("source")
    if src not in SOURCES:
        raise ValueError(f"source must be one of {SOURCES}")
    provider = _provider(body)

    def run(log):
        service.describe_task(task_id, src, provider=provider, log=log)
        return {"task": task_id}
    return start_job("describe", run, target=task_id)


def check_leakage(task_id: str, body: dict[str, Any]) -> str:
    task_id = _check(task_id, TASK, "task id")
    provider = _provider(body)
    if provider is None:
        raise ValueError("a provider is required for the model-based leakage check")

    def run(log):
        log("asking the model whether the description reveals the fix")
        d = service.check_leakage_model(task_id, provider)
        return {"task": task_id, "verdict": d["description"]["model_leakage"]["verdict"]}
    return start_job("check-leakage", run, target=task_id)


def approve(task_id: str, body: dict[str, Any]) -> dict[str, Any]:
    task_id = _check(task_id, TASK, "task id")
    data = service.review_data(task_id)
    note = str(body.get("note") or "").strip()[:500] or "approved in the web UI"
    return service.approve(task_id, acknowledge_warnings=bool(body.get("acknowledge_warnings")), note=note,
                           review_text=terminal.render_review(data))


def reject(task_id: str, body: dict[str, Any]) -> dict[str, Any]:
    reason = str(body.get("reason") or "").strip()[:500]
    if not reason:
        raise ValueError("a reason is required")
    return service.reject(_check(task_id, TASK, "task id"), reason)


def handle_get(parts: list[str], q: dict[str, list[str]]):
    """``parts`` after ``/api/intake``. Returns (data, status)."""
    if parts == ["repos"]:
        return repos(), 200
    if len(parts) == 3 and parts[0] == "repos" and parts[2] == "env":
        return environment(parts[1], q.get("rev", ["HEAD"])[0]), 200
    if len(parts) == 3 and parts[0] == "repos" and parts[2] == "candidates":
        return candidates(parts[1], q.get("since", [None])[0] or None,
                          relevance=q.get("relevance", ["1"])[0] != "0"), 200
    if len(parts) == 3 and parts[0] == "repos" and parts[2] == "scans":
        return scans(parts[1]), 200
    if parts == ["tasks"]:
        return tasks(), 200
    if len(parts) == 2 and parts[0] == "tasks":
        return review(parts[1]), 200
    if parts == ["jobs"]:
        return jobs(), 200
    if len(parts) == 2 and parts[0] == "jobs":
        j = job(parts[1], int(q.get("after", ["0"])[0]))
        return (j, 200) if j else ({"error": "no such job"}, 404)
    return {"error": "not found"}, 404


def handle_post(parts: list[str], body: dict[str, Any]):
    if parts == ["repos"]:
        return {"job": add_repo(body)}, 202
    if parts == ["verify"]:
        return {"job": verify(body)}, 202
    if parts == ["tasks"]:
        return {"job": create_task(body)}, 202
    if len(parts) == 3 and parts[0] == "repos" and parts[2] == "scan":
        return scan(parts[1], body), 200
    if parts == ["findings"]:
        return {"job": create_from_finding(body)}, 202
    if len(parts) == 3 and parts[0] == "tasks":
        tid, action = parts[1], parts[2]
        if action == "update":
            return update(tid, body), 200
        if action == "use":
            return use_description(tid, body), 200
        if action == "describe":
            return {"job": describe(tid, body)}, 202
        if action == "check-leakage":
            return {"job": check_leakage(tid, body)}, 202
        if action == "approve":
            return approve(tid, body), 200
        if action == "reject":
            return reject(tid, body), 200
    return {"error": "not found"}, 404
