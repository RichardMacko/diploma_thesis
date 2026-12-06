"""Intake phase F6: exploratory mode - static scan, findings, drafts without oracle, scanner recall
on known fixes, and the confirmed / unconfirmed experiment outcome."""
import json
import textwrap

import pytest

from asr.config import load_task
from asr.intake import scan as scanner
from asr.intake import service
from asr.intake.service import IntakeError
from asr.paths import layout
from asr.util import read_json
from test_intake import toy  # noqa: F401 - fixture


def rules_of(src: str) -> list[tuple[str, str]]:
    return [(f.rule, f.function) for f in scanner.scan_source(textwrap.dedent(src), "m.py")]


def test_rule_state_restore_after_await():
    assert rules_of('''
        class Pool:
            async def run(self, job):
                self.available -= 1
                await job()
                self.available += 1
        ''') == [("state-restore-after-await", "Pool.run")]
    assert rules_of('''
        class Pool:
            async def run(self, job):
                self.available -= 1
                try:
                    await job()
                finally:
                    self.available += 1
        ''') == []


def test_rule_cleanup_after_await_and_unshielded_cleanup():
    found = rules_of('''
        async def copy(src):
            conn = await src.connect()
            await conn.send(b"x")
            conn.close()

        async def guarded(lock, res):
            await lock.acquire()
            try:
                await res.work()
            finally:
                await res.aclose()

        async def shielded(res):
            try:
                await res.work()
            finally:
                with CancelScope(shield=True):
                    await res.aclose()
        ''')
    assert ("cleanup-after-await", "copy") in found
    assert ("unshielded-cleanup-await", "guarded") in found
    assert not [f for f in found if f[1] == "shielded"]


def test_rule_swallowed_cancellation_and_reraise():
    found = rules_of('''
        async def a(x):
            try:
                await x()
            except BaseException:
                pass

        async def b(x):
            try:
                await x()
            except asyncio.CancelledError:
                cleanup()
                raise

        async def c(x):
            try:
                await x()
            except ValueError:
                pass
        ''')
    assert ("swallowed-cancellation", "a") in found
    assert not [f for f in found if f[1] in ("b", "c") and f[0] == "swallowed-cancellation"]


def test_rule_interruptible_cleanup_method():
    found = scanner.scan_source(textwrap.dedent('''
        class TempDir:
            async def cleanup(self):
                await to_thread.run_sync(self._tempdir.cleanup)

        class Shielded:
            async def aclose(self):
                await checkpoint()
                with CancelScope(shield=True):
                    await to_thread.run_sync(self._file.close)

        class NotCleanup:
            async def read(self):
                await to_thread.run_sync(self._file.read)
        '''), "m.py")
    assert [(f.rule, f.function, f.confidence) for f in found] == [
        ("interruptible-cleanup-method", "TempDir.cleanup", "medium")]


def test_sync_functions_and_syntax_errors_are_ignored():
    assert rules_of("def f(self):\n    self.x = 1\n    g()\n    self.x = 2\n") == []
    assert scanner.scan_source("def (:\n", "bad.py") == []


def test_finding_ids_do_not_depend_on_line_numbers():
    src = "class P:\n    async def run(self, j):\n        self.n -= 1\n        await j()\n        self.n += 1\n"
    a = scanner.scan_source(src, "p.py")[0]
    b = scanner.scan_source("\n\n\n# moved\n" + src, "p.py")[0]
    assert a.id == b.id and a.line != b.line


def test_scan_is_stored_and_the_fix_removes_the_finding(toy):  # noqa: F811
    s = service.scan("toy", toy["base"])
    assert [(f["rule"], f["function"]) for f in s["findings"]] == [("state-restore-after-await", "Pool.run")]
    assert (layout().intake / "scans" / f"toy-{toy['base'][:12]}.json").exists()
    assert service.load_scan("toy")["revision"] == toy["base"]
    assert service.scan("toy", toy["fix"], save=False)["findings"] == []
    with pytest.raises(IntakeError, match="not found"):
        service.find_finding("toy", "f0000000000")


def test_scan_recall_on_known_fixes(toy):  # noqa: F811
    r = service.scan_recall("toy")         # the fix of the hand-made toy task (oracle index)
    assert r["fixes"] == 1 and r["measurable"] == 1 and r["hits"] == 1 and r["recall"] == 1.0
    row = r["rows"][0]
    assert row["fix"] == toy["fix"] and row["changed_functions"] == {"pool.py": ["Pool.run"]}
    assert row["hits"][0]["rule"] == "state-restore-after-await"
    assert list((layout().intake / "validation").glob("f6-scan-recall-toy-*.json"))


def test_exploratory_draft_review_approve(toy):  # noqa: F811
    f = service.scan("toy", toy["base"])["findings"][0]
    d = service.create_task_from_finding("toy", f["id"])
    tid = d["id"]
    assert d["mode"] == "exploratory" and d["status"] == "draft"
    assert d["verification"]["verdict"] == "environment-ok", d["verification"]
    assert d["verification"]["tests"] == ["tests/test_pool.py"]
    assert d["repository"]["fix_revision"] is None and d["finding"]["id"] == f["id"]
    assert d["files"]["source_hints"] == ["pool.py"] and d["files"]["hints_policy"] == "finding"
    assert any("no oracle" in u for u in d["uncertainties"])
    assert d["checks"]["can_approve"] and d["paths"]["oracle"] is None
    from asr.intake.terminal import render_review
    text = render_review(d)
    assert f"finding {f['id']}" in text and "environment check: environment-ok" in text
    assert not (layout().oracle / tid).exists()
    task = load_task(layout().tasks / tid)
    assert task.mode == "exploratory" and task.revision == toy["base"] and task.bug_source == "finding"
    assert "NOT been confirmed" in task.bug_report and f["id"] not in (layout().tasks / tid / "task.toml").read_text()
    # fix-based operations do not exist for exploratory tasks
    with pytest.raises(IntakeError, match="exploratory"):
        service.check_leakage_model(tid, provider=None)
    d = service.approve(tid, note="test")
    assert d["status"] == "ready" and load_task(layout().tasks / tid).status == "ready"
    assert {t["id"]: t["mode"] for t in service.intake_tasks()}[tid] == "exploratory"
    with pytest.raises(IntakeError, match="approved"):
        service.create_task_from_finding("toy", f["id"], force=True)


def test_environment_failure_blocks_approval(toy):  # noqa: F811
    manual = toy["root"] / "tasks" / "toy-manual" / "task.toml"      # an environment whose pytest cannot start
    manual.write_text(manual.read_text().replace("timeout_seconds = 60",
                                                 'timeout_seconds = 60\npytest_args = ["-p", "no_such_plugin"]'))
    from asr.intake.repos import add_repo
    add_repo(toy["up"].as_posix(), project="toy", env_from_task="toy-manual", default_split="development")
    f = service.scan("toy", toy["base"])["findings"][0]
    d = service.create_task_from_finding("toy", f["id"], task_id="toy-broken")
    assert d["verification"]["verdict"] == "environment-failure"
    assert not d["checks"]["can_approve"] and "environment not usable" in d["checks"]["blockers"][0]


def test_exploratory_pipeline_outcome(isolated_layout):
    """A run on an exploratory task records confirmed/unconfirmed, keeps the repair as a patch and
    skips the hidden evaluation (there is no oracle)."""
    from asr.config import RunConfig
    from asr.pipeline import run_experiment
    from test_pipeline_e2e import ScriptedProvider, script, setup_toy
    setup_toy(isolated_layout)
    t = isolated_layout / "tasks" / "toy-pool" / "task.toml"
    t.write_text('mode = "exploratory"\n' + t.read_text())
    import shutil
    shutil.rmtree(isolated_layout / "oracle" / "toy-pool")
    out = run_experiment("toy-pool", RunConfig(provider="scripted", stability_reruns=1, max_improvement_iterations=1),
                         run_id="explore", echo=None, provider=ScriptedProvider(script()))
    run = read_json(out / "run.json")
    assert run["status"] == "agent-completed", run.get("error")
    ex = run["outcome"]["exploratory"]
    assert ex["verdict"] == "confirmed" and ex["repaired"] and ex["repair_patch"] == "patches/repair.diff"
    assert (out / "patches" / "repair.diff").exists() and not (out / "evaluation.json").exists()
    ev = next(s for s in run["stages"] if s["name"] == "evaluate")
    assert ev["status"] == "skipped" and "exploratory" in ev.get("detail", "")
    assert "Finding confirmed" in (out / "report.md").read_text(encoding="utf-8")
    assert run["task"]["mode"] == "exploratory"
    json.dumps(run)
