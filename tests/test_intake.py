"""Intake (historical mode): mining, oracle verification by test transplantation, drafts,
leakage checks, review/approval, and the guarantees around existing hand-made tasks.

Real git, real sandboxes and real pytest runs (local executor) on a toy repository."""
import textwrap

import pytest

from asr.config import load_task
from asr.intake import service, terminal
from asr.intake.mining import mine, score_message
from asr.intake.repos import add_repo, github_slug, project_name
from asr.tomlwrite import dumps
from conftest import git

POOL = textwrap.dedent('''\
    class Pool:
        def __init__(self, size=1):
            self.available = size

        async def run(self, job):
            self.available -= 1
            await job()
            self.available += 1
''')
POOL_FIXED = POOL.replace("        await job()\n        self.available += 1\n",
                          "        try:\n            await job()\n        finally:\n            self.available += 1\n")
EXISTING_TEST = textwrap.dedent('''\
    import asyncio
    from pool import Pool


    def test_run():
        async def job():
            pass
        p = Pool()
        asyncio.run(p.run(job))
        assert p.available == 1
''')
REGRESSION_TEST = EXISTING_TEST + textwrap.dedent('''\


    def test_cancel_releases_slot():
        async def main():
            pool = Pool()
            started = asyncio.Event()
            async def job():
                started.set()
                await asyncio.sleep(10)
            t = asyncio.ensure_future(pool.run(job))
            await started.wait()
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)
            assert pool.available == 1
        asyncio.run(main())
''')
FEATURE_SRC = "\n\ndef drain(pool):\n    return pool.available\n"
FEATURE_TEST = "from pool import Pool, drain\n\n\ndef test_drain_after_cancel():\n    assert drain(Pool()) == 1\n"


@pytest.fixture
def toy(isolated_layout):
    """upstream history: base -> cancel fix (+ regression test) -> docs commit -> feature commit"""
    up = isolated_layout / "upstream"
    up.mkdir()
    git(up, "init", "-q")
    (up / "pool.py").write_text(POOL, newline="\n")
    (up / "tests").mkdir()
    (up / "tests" / "test_pool.py").write_text(EXISTING_TEST, newline="\n")
    git(up, "add", "-A"); git(up, "commit", "-qm", "initial")
    base = git(up, "rev-parse", "HEAD")
    (up / "pool.py").write_text(POOL_FIXED, newline="\n")
    (up / "tests" / "test_pool.py").write_text(REGRESSION_TEST, newline="\n")
    (up / "CHANGES.rst").write_text("Fixed Pool.run() leaking a slot\n", newline="\n")
    git(up, "add", "-A"); git(up, "commit", "-qm", "Fix Pool.run() leaking a slot on cancellation (#7)")
    fix = git(up, "rev-parse", "HEAD")
    (up / "README").write_text("cancel docs\n")
    git(up, "add", "-A"); git(up, "commit", "-qm", "Fix typo in cancel docs")
    (up / "pool.py").write_text(POOL_FIXED + FEATURE_SRC, newline="\n")
    (up / "tests" / "test_drain.py").write_text(FEATURE_TEST, newline="\n")
    git(up, "add", "-A"); git(up, "commit", "-qm", "Fix missing drain() helper after cancel")
    feature = git(up, "rev-parse", "HEAD")
    # an existing hand-made task supplies the environment (as --env-from-task does for anyio)
    tdir = isolated_layout / "tasks" / "toy-manual"
    tdir.mkdir()
    (tdir / "task.toml").write_text(textwrap.dedent(f'''\
        id = "toy-manual"
        project = "toy"
        [repository]
        url = "{up.as_posix()}"
        revision = "{base}"
        [bug]
        title = "manual"
        report = "manual task"
        [environment]
        executor = "local"
        env = {{ PYTHONPATH = "{{work}}" }}
        timeout_seconds = 60
        '''))
    odir = isolated_layout / "oracle" / "toy-manual"
    odir.mkdir()
    (odir / "oracle.toml").write_text(f'task = "toy-manual"\nbuggy_revision = "{base}"\nfix_revision = "{fix}"\n'
                                      'hidden_tests = ["tests/test_pool.py::test_cancel_releases_slot"]\n')
    add_repo(up.as_posix(), project="toy", env_from_task="toy-manual", default_split="development")
    return {"up": up, "base": base, "fix": fix, "feature": feature, "root": isolated_layout}


def test_url_helpers():
    assert github_slug("https://github.com/agronholm/anyio.git") == "agronholm/anyio"
    assert github_slug("git@github.com:encode/httpcore.git") == "encode/httpcore"
    assert project_name("https://github.com/redis/redis-py") == "redis-py"


def test_message_scoring_is_transparent():
    inter, total, kw, reasons = score_message("Shield TemporaryDirectory.cleanup() from cancellation (#1316)", "")
    assert {"shield", "cancel"} <= set(kw) and inter >= 6 and any("shield" in r for r in reasons)
    _, flaky, _, _ = score_message("Fix flaky test_cancel on trio", "")
    assert flaky < total


def test_mining_finds_fix_and_filters_noise(toy):
    res = mine(load_mirror("toy"))
    shas = [c.sha for c in res.candidates]
    assert toy["fix"] in shas and toy["feature"] in shas
    assert res.stats["commits_scanned"] == 4 and res.stats["candidates"] == 2   # docs commit has no tests
    fix = next(c for c in res.candidates if c.sha == toy["fix"])
    assert fix.pr == 7 and fix.covered_by == ["toy-manual"]
    assert fix.mutants and fix.mutants.get("delete-finally-body") == 1
    assert "+1 changelog entry (user-visible fix)" in fix.reasons


def load_mirror(project):
    from asr.intake.repos import load_repo
    return load_repo(project).mirror()


def test_verification_derives_the_hidden_test(toy):
    v = service.verify_commit("toy", toy["fix"], reruns=2)
    assert v["verdict"] == "verified", v["reason"]
    assert v["buggy_revision"] == toy["base"]
    assert v["hidden_tests"] == ["tests/test_pool.py::test_cancel_releases_slot"]
    assert v["hidden_test_files"] == ["tests/test_pool.py"]
    assert v["counts"]["pass_to_pass"] == 1
    assert v["fix_scope"] == {"pool.py": ["Pool.run"]}


def test_feature_commit_is_rejected_as_api_change(toy):
    v = service.verify_commit("toy", toy["feature"], reruns=2)
    assert v["verdict"] == "rejected" and v["reason"].startswith("buggy-collection-error")


def test_draft_review_approve_and_run_gate(toy):
    report = "When the task running `Pool.run()` is cancelled while the job awaits, the slot is never returned."
    data = service.create_task("toy", toy["fix"], task_id="toy-fix", title="Pool.run() leaks a slot",
                               report=report, reruns=2)
    assert data["status"] == "draft" and data["checks"]["can_approve"]
    # versioned curation records hold no absolute local paths (they would reveal the home directory)
    rec_text = (toy["root"] / "intake" / "tasks" / "toy-fix" / "intake.json").read_text()
    assert str(toy["root"]) not in rec_text and str(toy["root"]).replace("\\", "\\\\") not in rec_text
    assert data["verification"]["log_dir"].startswith("<workspace>/projects/toy/intake/verify/")
    assert data["files"]["source_hints"] == ["pool.py"]               # resolved from `Pool.run()` in the report
    assert data["split"]["value"] == "development"
    # agent-visible task: draft, no fix information; oracle: fix + hidden test
    task_text = (toy["root"] / "tasks" / "toy-fix" / "task.toml").read_text()
    assert toy["fix"][:7] not in task_text and "#7" not in task_text
    t = load_task("toy-fix")
    assert (t.status, t.mode, t.hints_policy, t.revision) == ("draft", "historical", "issue", toy["base"])
    from asr.evaluation.oracle import load_oracle
    o = load_oracle("toy-fix")
    assert o.fix_revision == toy["fix"] and o.hidden_tests == ["tests/test_pool.py::test_cancel_releases_slot"]
    # a draft never runs by accident
    from asr.pipeline import TaskNotReady, run_experiment
    with pytest.raises(TaskNotReady):
        run_experiment("toy-fix", echo=None)
    # leakage: the fix's PR number blocks approval, an identifier added by the fix warns
    data = service.update_draft("toy-fix", report=report + " See #7.")
    assert data["leakage"]["blocking"] and not data["checks"]["can_approve"]
    with pytest.raises(service.IntakeError):
        service.approve("toy-fix")
    data = service.update_draft("toy-fix", report=report + " Wrap it in try/finally.")
    assert data["checks"]["warnings"] == 1 and data["checks"]["can_approve"]
    with pytest.raises(service.IntakeError, match="acknowledged"):
        service.approve("toy-fix")
    # hand edit of the draft file is taken over at review time
    p = toy["root"] / "tasks" / "toy-fix" / "task.toml"
    p.write_text(p.read_text().replace("Wrap it in try/finally.", "Expected: the slot is returned."))
    data = service.review_data("toy-fix")
    assert data["checks"]["warnings"] == 0 and "Expected: the slot" in data["description"]["report"]
    # interactive approval through the terminal front-end
    answers = iter(["a", "y", "checked by test"])
    out = []
    assert terminal.interactive_review("toy-fix", ask=lambda _: next(answers), say=out.append) == "ready"
    assert load_task("toy-fix").status == "ready"
    assert (toy["root"] / "intake" / "tasks" / "toy-fix" / "review.md").exists()
    assert any("7. Might the description reveal the fix?" in s for s in out)
    with pytest.raises(service.IntakeError):            # approved tasks are never overwritten
        service.create_task("toy", toy["fix"], task_id="toy-fix", force=True, reruns=1)


def test_task_id_never_contains_the_fix_commit(toy):
    with pytest.raises(service.IntakeError, match="contains the fix commit id"):
        service.create_task("toy", toy["fix"], task_id=f"toy-{toy['fix'][:7]}", reruns=1)
    assert service._task_id("toy", toy["base"]) == f"toy-{toy['base'][:7]}"   # default: buggy revision


def test_existing_manual_task_and_oracle_are_never_overwritten(toy):
    before = (toy["root"] / "oracle" / "toy-manual" / "oracle.toml").read_text()
    with pytest.raises(service.IntakeError, match="never overwritten"):
        service.create_task("toy", toy["fix"], task_id="toy-manual", force=True, reruns=1)
    assert (toy["root"] / "oracle" / "toy-manual" / "oracle.toml").read_text() == before


def test_rejected_candidate_cannot_be_approved(toy):
    data = service.create_task("toy", toy["feature"], task_id="toy-feature", title="t", report="r", reruns=1)
    assert data["verification"]["verdict"] == "rejected" and not data["checks"]["can_approve"]
    assert not (toy["root"] / "oracle" / "toy-feature").exists()        # no oracle without hidden tests
    service.reject("toy-feature", "feature, not a bug")
    assert load_task("toy-feature").status == "rejected"


def test_hang_on_buggy_revision_is_inconclusive_not_rejected(isolated_layout):
    up = isolated_layout / "hang"
    up.mkdir()
    git(up, "init", "-q")
    (up / "mod.py").write_text(HANG_BUGGY, newline="\n")
    (up / "tests").mkdir()
    (up / "tests" / "test_mod.py").write_text("def test_nothing():\n    pass\n", newline="\n")
    git(up, "add", "-A"); git(up, "commit", "-qm", "initial")
    (up / "mod.py").write_text("def ready():\n    return True\n", newline="\n")
    (up / "tests" / "test_mod.py").write_text(HANG_TEST, newline="\n")
    git(up, "add", "-A"); git(up, "commit", "-qm", "Fix ready() hang on cancel")
    fix = git(up, "rev-parse", "HEAD")
    tdir = isolated_layout / "tasks" / "hang-env"
    tdir.mkdir()
    (tdir / "task.toml").write_text(HANG_TASK.format(url=up.as_posix()))
    add_repo(up.as_posix(), project="hang", env_from_task="hang-env")
    v = service.verify_commit("hang", fix, reruns=1)
    assert v["verdict"] == "inconclusive" and v["reason"].startswith("buggy-timeout")


HANG_BUGGY = "import time\n\n\ndef ready():\n    time.sleep(60)\n    return True\n"
HANG_TEST = "from mod import ready\n\n\ndef test_ready():\n    assert ready()\n"
HANG_TASK = textwrap.dedent('''    id = "hang-env"
    project = "hang"
    [repository]
    url = "{url}"
    revision = "x"
    [bug]
    title = "t"
    report = "r"
    [environment]
    executor = "local"
    env = {{ PYTHONPATH = "{{work}}" }}
    timeout_seconds = 8
    ''')


def test_exploratory_mode_is_reserved_in_the_api():
    with pytest.raises(NotImplementedError, match="F6"):
        service.scan("toy")


def test_toml_writer_round_trips():
    import tomllib
    data = {"id": "x", "n": 3, "ok": True, "bug": {"report": 'line "1"\nline \\2\n"""end"', "hints": ["a", "b"]},
            "environment": {"env": {"PYTHONPATH": "{work}/src"}}}
    assert tomllib.loads(dumps(data)) == data
