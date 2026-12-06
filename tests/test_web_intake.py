"""Intake phase F5: the web wizard's HTTP API over asr.intake.service (real server on a free
port, real git / sandboxes / pytest on the toy repository, no Docker)."""
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from asr.web.server import Handler
from test_intake import toy  # noqa: F401 - fixture


@pytest.fixture
def web(toy):  # noqa: F811
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def call(path, body=None):
        req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def wait(job_id, timeout=240):
        t0 = time.time()
        while time.time() - t0 < timeout:
            st, j = call(f"/api/intake/jobs/{job_id}")
            assert st == 200
            if j["status"] != "running":
                return j
            time.sleep(0.3)
        raise AssertionError("job did not finish")

    yield call, wait, toy
    httpd.shutdown()


def test_wizard_flow_create_review_edit_approve(web):
    call, wait, toy = web
    st, repos = call("/api/intake/repos")
    assert st == 200 and [r["project"] for r in repos] == ["toy"]
    st, cands = call("/api/intake/repos/toy/candidates?relevance=0")
    assert st == 200 and toy["fix"] in [c["sha"] for c in cands["candidates"]]
    st, r = call("/api/intake/tasks", {"project": "toy", "commit": toy["fix"][:12], "task_id": "toy-web", "reruns": 1})
    assert st == 202
    job = wait(r["job"])
    assert job["status"] == "done", job
    assert job["result"] == {"task": "toy-web"} and any("verdict: verified" in l for l in job["log"])
    st, d = call("/api/intake/tasks/toy-web")
    assert st == 200 and d["status"] == "draft" and d["description"]["source"] == "changelog"
    assert d["repository"]["fix_revision"] == toy["fix"]                  # curator page shows hidden data
    # the experiment monitor lists only approved tasks
    st, ready = call("/api/tasks")
    assert "toy-web" not in [t["id"] for t in ready]
    st, d = call("/api/intake/tasks/toy-web/update", {"title": "Pool.run() loses a slot on cancellation",
                                                      "report": "Cancelling a running job leaves available at 0.",
                                                      "source_hints": "pool.py"})
    assert st == 200 and d["description"]["source"] == "manual" and d["files"]["source_hints"] == ["pool.py"]
    st, d = call("/api/intake/tasks/toy-web/use", {"source": "changelog"})
    assert st == 200 and d["description"]["source"] == "changelog"
    st, d = call("/api/intake/tasks/toy-web/approve", {"note": "test"})
    if d.get("error"):                                                   # leakage warnings must be acknowledged
        assert "acknowledged" in d["error"]
        st, d = call("/api/intake/tasks/toy-web/approve", {"note": "test", "acknowledge_warnings": True})
    assert st == 200 and d["status"] == "ready"
    st, ready = call("/api/tasks")
    assert "toy-web" in [t["id"] for t in ready]
    st, d = call("/api/intake/tasks/toy-web/update", {"title": "x"})
    assert st == 400 and "only drafts" in d["error"]
    st, jobs = call("/api/intake/jobs")
    assert jobs[0]["kind"] == "create-task" and jobs[0]["status"] == "done"


def test_input_validation_and_errors(web):
    call, wait, toy = web
    assert call("/api/intake/tasks", {"project": "../etc", "commit": "abc1234"})[0] == 400
    assert call("/api/intake/tasks", {"project": "toy", "commit": "HEAD; rm -rf /"})[0] == 400
    assert call("/api/intake/repos", {"url": "file:///etc/passwd"})[0] == 400
    assert call("/api/intake/tasks/toy-x/describe", {"source": "pr-body"})[0] == 400
    assert call("/api/intake/tasks/toy-x/check-leakage", {"provider": "evil"})[0] == 400
    assert call("/api/intake/tasks/toy-x/reject", {"reason": ""})[0] == 400
    assert call("/api/intake/repos/toy/candidates?since=yesterday")[0] == 400
    assert call("/api/intake/jobs/doesnotexist")[0] == 404
    st, d = call("/api/intake/tasks/no-such-task")
    assert st == 400 and d["error"]
    # a failing job reports its error instead of crashing the server
    st, r = call("/api/intake/tasks", {"project": "toy", "commit": "deadbeef", "reruns": 1})
    job = wait(r["job"])
    assert job["status"] == "error" and "not found" in job["error"]


def test_reject_and_static_files(web):
    call, wait, toy = web
    st, r = call("/api/intake/tasks", {"project": "toy", "commit": toy["feature"], "task_id": "toy-feat", "reruns": 1})
    wait(r["job"])
    st, d = call("/api/intake/tasks/toy-feat/reject", {"reason": "feature, not a bug fix"})
    assert st == 200 and d["status"] == "rejected"
    st, tasks = call("/api/intake/tasks")
    assert {t["id"]: t["status"] for t in tasks}["toy-feat"] == "rejected"
    from asr.web.server import STATIC
    assert (STATIC / "intake.js").exists() and "intake.js" in (STATIC / "index.html").read_text(encoding="utf-8")


def test_exploratory_scan_and_draft_from_finding(web):
    """Phase F6 through the web API: scan, list stored scans, draft from a finding, review, approve."""
    call, wait, toy = web
    st, s = call("/api/intake/repos/toy/scans")
    assert st == 200 and s == {"scans": [], "latest": None}
    st, s = call("/api/intake/repos/toy/scan", {"rev": toy["base"]})
    assert st == 200 and [f["rule"] for f in s["findings"]] == ["state-restore-after-await"]
    st, listed = call("/api/intake/repos/toy/scans")
    assert listed["latest"]["revision"] == toy["base"] and len(listed["scans"]) == 1
    fid = s["findings"][0]["id"]
    assert call("/api/intake/findings", {"project": "toy", "finding": "../x"})[0] == 400
    assert call("/api/intake/repos/toy/scan", {"rev": "HEAD; rm -rf /"})[0] == 400
    st, r = call("/api/intake/findings", {"project": "toy", "finding": fid, "rev": toy["base"], "task_id": "toy-explore"})
    assert st == 202
    job = wait(r["job"])
    assert job["status"] == "done", job
    st, d = call("/api/intake/tasks/toy-explore")
    assert d["mode"] == "exploratory" and d["finding"]["id"] == fid and d["repository"]["fix_revision"] is None
    assert d["verification"]["verdict"] == "environment-ok"
    st, err = call("/api/intake/tasks/toy-explore/describe", {"source": "changelog"})
    wait(err["job"])                                    # fix-based operations fail as a job error, not a crash
    st, d = call("/api/intake/tasks/toy-explore/approve", {"note": "test"})
    assert st == 200 and d["status"] == "ready", d
    st, ready = call("/api/tasks")
    assert "toy-explore" in [t["id"] for t in ready]
