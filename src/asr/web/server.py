from __future__ import annotations

import json
import mimetypes
import re
import subprocess
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from asr.config import list_tasks
from asr.events import read_events
from asr.paths import layout
from asr.records import find_run_dir, list_runs, run_index_dir
from asr.skills.frontmatter import split_frontmatter
from asr.skills.registry import SkillRegistry
from asr.util import read_json, run_id_now

STATIC = Path(__file__).parent / "static"
_PROCS: dict[str, subprocess.Popen] = {}
_LOCK = threading.Lock()
_RUN_ID = re.compile(r"^[A-Za-z0-9_.\-]+$")


def _running(run_id: str) -> bool | None:
    p = _PROCS.get(run_id)
    return None if p is None else p.poll() is None


def api_runs():
    runs = list_runs()
    for r in runs:
        r["process_alive"] = _running(r["run_id"])
        if r["status"] == "running" and r["process_alive"] is False:
            r["status"] = "aborted"
    return runs


def api_run(run_id: str):
    d = find_run_dir(run_id)
    if not d:
        return None
    run = read_json(d / "run.json") or {}
    alive = _running(run_id)
    if run.get("status") == "running" and alive is False:
        run["status"] = "aborted"
    tests = {}
    for p in sorted((d / "tests").glob("*.py")):
        tests[p.name] = p.read_text(encoding="utf-8")
    out = {"run": run, "evaluation": read_json(d / "evaluation.json"), "process_alive": alive,
           "report": (d / "report.md").read_text(encoding="utf-8") if (d / "report.md").exists() else None,
           "tests": tests}
    if run.get("kind") == "repository":
        out["files"] = {name: (d / name).read_text(encoding="utf-8", errors="replace")[:400000]
                        for name in ("new-tests.diff", "accepted-fixes.diff", "decisions.md") if (d / name).is_file()}
        out["timeline"] = _test_timeline(d / "test-runs.log")
    return out


_LOG_LINE = re.compile(r"^(\S+) fix=(True|False) status=(\S+) args=(.*)$")


def _test_timeline(path: Path) -> list[dict]:
    """The test runs of a whole-repository run, in order, from its test-runs.log."""
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = _LOG_LINE.match(line.strip())
        if m:
            rows.append({"ts": m[1], "fix": m[2] == "True", "status": m[3], "args": m[4]})
    return rows


def api_battery():
    from asr.skills.battery import load_record, patterns
    record = load_record()
    return [{**{k: p[k] for k in ("id", "title", "text") if k in p}, "record": record.get(p["id"], {})}
            for p in patterns()]


def api_skills():
    reg = SkillRegistry()
    out = []
    for s in reg.skills.values():
        hist = sorted(p.name for p in (s.path / "history").iterdir()) if (s.path / "history").exists() else []
        data = sorted(p.name for p in s.path.glob("*.toml"))
        cl = s.path / "CHANGELOG.md"
        out.append({"name": s.name, "version": s.version, "description": s.description, "stages": s.stages,
                    "applies_when": s.applies_when, "priority": s.priority, "sha256": s.sha256[:16],
                    "body": s.body, "changelog": cl.read_text(encoding="utf-8") if cl.exists() else "",
                    "history": hist, "data_files": data})
    return out


def api_knowledge():
    def items(kind):
        d = layout().knowledge / kind
        res = []
        for p in sorted(d.glob("*.md")) + sorted(d.glob("*/proposal.md")):
            meta, body = split_frontmatter(p.read_text(encoding="utf-8"))
            res.append({**meta, "body": body})
        return res
    return {"lessons": items("lessons"), "proposals": items("proposals")}


def api_review():
    from asr.skills.review import experience_summary, pending, skill_candidates
    exp = experience_summary()
    return {"pending": pending(), "experience": {k: exp[k] for k in ("path", "id", "entries")},
            "skill_candidates": skill_candidates()}


def start_run(body: dict) -> str:
    task = body.get("task")
    if task not in {t.id for t in list_tasks() if t.status == "ready"}:
        raise ValueError(f"unknown or unapproved task {task!r}")
    provider = body.get("provider", "claude-code")
    if provider not in ("claude-code", "anthropic", "replay"):
        raise ValueError("bad provider")
    run_id = run_id_now(task)
    cmd = [sys.executable, "-m", "asr", "run", task, "--run-id", run_id, "--provider", provider, "--quiet"]
    model = str(body.get("model") or "").strip()
    if model and re.fullmatch(r"[A-Za-z0-9.\-_]+", model):
        cmd += ["--model", model]
    if provider == "replay":
        src = str(body.get("replay") or "")
        if not _RUN_ID.match(src):
            raise ValueError("replay needs a source run id")
        cmd += ["--replay", src]
    cmd += ["--max-improve", str(int(body.get("max_improve", 3)))]
    if body.get("no_eval"):
        cmd.append("--no-eval")
    experience = str(body.get("experience") or "latest").strip()
    if not re.fullmatch(r"latest|off|[EX]-[A-Za-z0-9\-]+", experience):
        raise ValueError("experience must be latest, off or a snapshot id")
    cmd += ["--experience", experience]
    for st in body.get("disable_stage") or []:
        if st in ("improve", "strategy"):
            cmd += ["--disable-stage", st]
    log = open(run_index_dir() / f"{run_id}.log", "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=str(layout().root),
                            env=None, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    with _LOCK:
        _PROCS[run_id] = proc
    return run_id


class Handler(BaseHTTPRequestHandler):
    server_version = "asr-web"

    def log_message(self, fmt, *args):  # quiet
        pass

    def _json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _static(self, name):
        p = (STATIC / name).resolve()
        if not p.is_relative_to(STATIC.resolve()) or not p.is_file():
            return self._json({"error": "not found"}, 404)
        data = p.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", (mimetypes.guess_type(p.name)[0] or "text/plain") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        parts = [p for p in u.path.split("/") if p]
        try:
            if not parts:
                return self._static("index.html")
            if parts[0] != "api":
                return self._static("/".join(parts))
            if len(parts) >= 2 and parts[1] == "intake":
                from asr.intake.service import IntakeError
                from asr.web import intake_api
                try:
                    data, status = intake_api.handle_get(parts[2:], q)
                except (IntakeError, ValueError, FileNotFoundError) as exc:
                    data, status = {"error": str(exc)}, 400
                return self._json(data, status)
            if parts[1:] == ["tasks"]:
                return self._json([{**t.agent_view(), **t.metadata()} for t in list_tasks() if t.status == "ready"])
            if parts[1:] == ["skills"]:
                return self._json(api_skills())
            if parts[1:] == ["review"]:
                return self._json(api_review())
            if parts[1:] == ["battery"]:
                return self._json(api_battery())
            if parts[1:] == ["knowledge"]:
                return self._json(api_knowledge())
            if parts[1:] == ["runs"]:
                return self._json(api_runs())
            if len(parts) >= 3 and parts[1] == "runs" and _RUN_ID.match(parts[2]):
                rid = parts[2]
                if len(parts) == 3:
                    data = api_run(rid)
                    return self._json(data) if data else self._json({"error": "not found"}, 404)
                d = find_run_dir(rid)
                if not d:
                    return self._json({"error": "not found"}, 404)
                if parts[3] == "events":
                    return self._json(read_events(d / "events.jsonl", int(q.get("after", ["0"])[0])))
                if parts[3] == "artifact":
                    rel = q.get("path", [""])[0]
                    p = (d / rel).resolve()
                    if not p.is_relative_to(d.resolve()) or not p.is_file():
                        return self._json({"error": "not found"}, 404)
                    return self._json({"path": rel, "content": p.read_text(encoding="utf-8", errors="replace")[:400000]})
            return self._json({"error": "not found"}, 404)
        except Exception as exc:  # noqa: BLE001
            return self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            if u.path == "/api/runs":
                return self._json({"run_id": start_run(body)}, 201)
            if u.path.startswith("/api/intake/"):
                from asr.intake.service import IntakeError
                from asr.web import intake_api
                try:
                    data, status = intake_api.handle_post([x for x in u.path.split("/") if x][2:], body)
                except IntakeError as exc:
                    data, status = {"error": str(exc)}, 400
                return self._json(data, status)
            m = re.fullmatch(r"/api/review/(R[0-9a-f]{5})", u.path)
            if m:
                from asr.skills.review import decide
                text = body.get("text")
                return self._json(decide(m.group(1), str(body.get("decision")),
                                         text=str(text) if text else None, note=str(body.get("note") or "")))
            m = re.fullmatch(r"/api/runs/([A-Za-z0-9_.\-]+)/lessons", u.path)
            if m:
                from asr.skills.evolution import extract_lessons
                return self._json({"lessons": [p.stem for p in extract_lessons(m.group(1))]})
            return self._json({"error": "not found"}, 404)
        except (ValueError, PermissionError, FileNotFoundError) as exc:
            return self._json({"error": str(exc)}, 400)
        except Exception as exc:  # noqa: BLE001 - always answer the page
            return self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"ASR web UI on http://{host}:{port}  (Ctrl+C to stop)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
