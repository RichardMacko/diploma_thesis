"""Repository mode of `asr run`: sandbox, battery snapshot, test runs on the repository and on a fix copy,
recording in the same place as every other run, the pattern record, and battery proposals in review.
The interactive agent is replaced by a scripted launcher."""
import json
from pathlib import Path

from asr import repository
from asr.config import Environment
from asr.records import find_run_dir, list_runs
from asr.skills import battery
from asr.skills import review
from asr.util import read_json
from asr.workspace import ensure_mirror
from conftest import git

BUGGY = "def take(pool):\n    pool.append(1)\n    return len(pool)\n"
FIXED = "def take(pool):\n    return len(pool)\n"
TEST = "from pkg.m import take\n\ndef test_take_leaves_pool_unchanged():\n    p = []\n    take(p)\n    assert p == []\n"
SEED = """# Test-pattern battery

Intro.

## P1: Waiter cancelled right after the hand-off

A waiter is cancelled after the hand-off.

- fits: waiting queues
- techniques: cancelled-after-signal
- invariants: resource-released

### Test skeleton

```python
async def test_x(): ...
```

- key: battery:waiter-cancelled-after-hand-off
- added: 2026-12-08
- source: seed
"""
PROPOSAL = ("Counters changed before an await must be restored in finally.\n\n- fits: counters\n"
            "- techniques: cancel-at-await-point\n- invariants: resource-released\n\n### Test skeleton\n\n"
            "```python\nasync def test_counter_restored(): ...\n```")


def _toy(isolated_layout):
    up = isolated_layout / "up"
    (up / "pkg").mkdir(parents=True)
    (up / "pkg" / "__init__.py").write_text("")
    (up / "pkg" / "m.py").write_text(BUGGY)
    (up / "tests").mkdir()
    (up / "tests" / "test_existing.py").write_text("def test_ok():\n    assert True\n")
    git(up, "init", "-q"); git(up, "add", "-A"); git(up, "commit", "-qm", "c1")
    url = "https://example.invalid/toy.git"
    mirror = ensure_mirror("toy", url, source=str(up))
    return url, mirror, mirror.resolve("HEAD")


def test_repository_run_records_tests_fix_check_battery_and_review(isolated_layout, capsys):
    url, mirror, rev = _toy(isolated_layout)
    battery.battery_file().write_text(SEED, encoding="utf-8")
    env = Environment(executor="local", env={"PYTHONPATH": "{work}"})
    seen = {}

    def agent(out: Path, model):            # what the model and the human do during the session
        rec = read_json(out / "run.json")
        rid, repo = rec["run_id"], Path(rec["sandbox"])
        seen["prompt"] = repository.system_prompt(out)
        seen["battery"] = (repo / repository.WORK / "battery.md").read_text(encoding="utf-8")
        (repo / "tests" / "test_interruption_m.py").write_text(TEST)
        seen["fails"] = repository.run_tests(rid, ["tests/test_interruption_m.py"])
        (repo / repository.WORK / "fix" / "pkg").mkdir(parents=True)
        (repo / repository.WORK / "fix" / "pkg" / "m.py").write_text(FIXED)
        seen["fix_passes"] = repository.run_tests(rid, ["tests/"], fix=True)
        seen["untouched"] = (repo / "pkg" / "m.py").read_text() == BUGGY
        (repo / "pkg" / "m.py").write_text(FIXED)                      # the human accepted the edit
        (repo / repository.WORK / "report.md").write_text("# model report\n")
        (repo / repository.WORK / "results.json").write_text(json.dumps({
            "suitable": True,
            "findings": [{"id": "F1", "title": "pool grows", "tests": ["tests/test_interruption_m.py::test_take"],
                          "patterns": ["P1"], "decision": "apply"}],
            "patterns_used": [{"pattern": "P1", "tests": ["x"], "result": "bug"},
                              {"pattern": "P9", "result": "bug"}],          # unknown pattern: ignored
            "battery_proposals": [{"title": "Counter restored after a cancelled await", "text": PROPOSAL,
                                   "why": "F1"}],
            "lessons": [{"title": "Pool-like counters leak on cancel", "kind": "try-first", "stage": "exploration",
                         "lesson": "Check counters changed before an await first.", "evidence": ["F1"]}]}))
        return 0

    out = repository.run("toy", url, rev, mirror, env, None, model="sonnet", run_id="r1",
                         log=lambda *_: None, launcher=agent)
    assert find_run_dir("r1") == out and out.parent.name == "experiments"
    assert "Step 7" in seen["prompt"] and repository.test_command("r1") in seen["prompt"]
    assert "Experience: none for this run" in seen["prompt"] and "battery.md` (version B-" in seen["prompt"]
    assert "- record: not used in any run yet" in seen["battery"]
    assert seen["fails"] == 1 and seen["fix_passes"] == 0 and seen["untouched"]
    assert "status=fail on=repository" in capsys.readouterr().out

    rec = read_json(out / "run.json")
    assert rec["kind"] == "repository" and rec["status"] == "finished" and rec["battery"].startswith("B-")
    o = rec["outcome"]
    assert o["new_test_files"] == ["tests/test_interruption_m.py"] and o["accepted_fix_files"] == ["pkg/m.py"]
    assert o["findings"] == 1 and o["decisions"] == {"apply": 1} and o["test_runs"] == 2
    assert "test_take_leaves_pool_unchanged" in (out / "new-tests.diff").read_text()
    assert "pool.append" in (out / "accepted-fixes.diff").read_text()
    assert repository.WORK not in (out / "new-tests.diff").read_text()
    report = (out / "report.md").read_text()
    assert report.startswith("# Run r1") and "findings: 1 (apply 1)" in report and "# model report" in report
    assert [r["task"] for r in list_runs()] == ["repo:toy"] and list_runs()[0]["kind"] == "repository"

    # the pattern record is kept by the framework (facts), once per run
    assert rec["battery_record"] == ["P1"]
    assert "found a real bug 1x" in battery.snapshot()["text"]
    assert battery.update_record("r1", [{"pattern": "P1", "result": "bug"}]) == []

    # lesson and battery proposal wait for the human; adding the proposal writes the battery text
    titles = {c["title"]: c for c in review.pending()}
    assert "Pool-like counters leak on cancel" in titles
    cand = titles["Counter restored after a cancelled await"]
    assert cand["kind"] == "battery" and cand["status"] == "new"
    res = review.decide(cand["id"], "add")
    assert res["entry"] == "P2" and res["file"] == "battery"
    text = battery.battery_file().read_text(encoding="utf-8")
    assert "## P2: Counter restored after a cancelled await" in text and "- source: r1" in text
    assert "Counter restored" not in (isolated_layout / "knowledge" / "experience.md").read_text(encoding="utf-8") \
        if (isolated_layout / "knowledge" / "experience.md").exists() else True


def test_improving_a_pattern_keeps_its_description_and_lists(isolated_layout):
    battery.battery_file().write_text(SEED, encoding="utf-8")
    old = battery.patterns()[0]["text"]
    merged = battery.merge(old, "- note: trigger the hand-off without suspending\n\n### Test skeleton\n\n"
                                "```python\nasync def test_new():\n    await trigger()\n```")
    assert "A waiter is cancelled after the hand-off." in merged and "- fits: waiting queues" in merged
    assert "- note: trigger the hand-off without suspending" in merged
    assert "    await trigger()" in merged and "async def test_x" not in merged
    assert "- key:" not in merged and "## P1" not in merged
    # a revised description and list line replace the old ones; notes accumulate, duplicates dropped
    revised = battery.merge(old, "A waiter is cancelled after the hand-off, revised.\n- fits: waiting queues, pools\n"
                                 "- note: trigger the hand-off without suspending.\n- note: second note")
    assert revised.count("- fits:") == 1 and "- fits: waiting queues, pools" in revised
    assert "revised." in revised and "A waiter is cancelled after the hand-off.\n" not in revised
    assert revised.count("- note: trigger") <= 1 and "- note: second note" in revised
    pid, updated = battery.add_or_update("battery:waiter-cancelled-after-hand-off", "Waiter cancelled right after "
                                         "the hand-off", merged, ["r9"])
    text = battery.battery_file().read_text(encoding="utf-8")
    assert (pid, updated) == ("P1", True) and text.count("## P1:") == 1 and "- source: seed, r9" in text
    assert "- fits: waiting queues" in text and "- updated: " in text


CLEANUP = ("import asyncio\n\nasync def use(pool):\n    pool.append(1)\n    try:\n        await asyncio.sleep(0)\n"
           "    finally:\n        pool.remove(1)\n")
WEAK = "import asyncio\nfrom pkg.c import use\n\ndef test_use_runs():\n    asyncio.run(use([]))\n"
STRONG = ("import asyncio\nfrom pkg.c import use\n\ndef test_use_releases():\n    p = []\n    asyncio.run(use(p))\n"
          "    assert p == [], 'resource-released'\n")


def test_mutation_check_runs_in_the_session_on_a_copy(isolated_layout, capsys):
    url, mirror, rev = _toy(isolated_layout)
    env = Environment(executor="local", env={"PYTHONPATH": "{work}"})

    def agent(out: Path, model):
        rec = read_json(out / "run.json")
        rid, repo = rec["run_id"], Path(rec["sandbox"])
        (repo / "pkg" / "c.py").write_text(CLEANUP)          # stands in for production code
        (repo / "tests" / "test_weak.py").write_text(WEAK)
        (repo / "tests" / "test_strong.py").write_text(STRONG)
        assert repository.mutate(rid, "pkg/c.py", ["tests/test_weak.py"]) == 0
        weak = capsys.readouterr().out
        assert "survived  M02 delete-finally-body" in weak and "killed 0" in weak
        assert repository.mutate(rid, "pkg/c.py", ["tests/test_strong.py"]) == 0
        assert "killed    M02 delete-finally-body" in capsys.readouterr().out
        assert (repo / "pkg" / "c.py").read_text() == CLEANUP      # the real file is never mutated
        assert repository.mutate(rid, "pkg/m.py", ["tests/"]) == 0   # no interruption mutants there
        assert "no interruption-safety mutants" in capsys.readouterr().out
        return 0

    out = repository.run("toy", url, rev, mirror, env, None, run_id="m1", log=lambda *_: None, launcher=agent,
                         use_battery=False)
    rec = read_json(out / "run.json")
    assert [m["file"] for m in rec["mutation"]] == ["pkg/c.py", "pkg/c.py"]
    assert rec["mutation"][0]["survived"] >= 1 and rec["mutation"][1]["killed"] >= 1
    assert rec["outcome"]["mutants_killed"] >= 1 and "mutation checks: 2" in (out / "report.md").read_text()
    assert "none for this run: plan the tests" in repository.system_prompt(out)


def test_repository_run_on_a_heldout_revision_learns_nothing(isolated_layout):
    url, mirror, rev = _toy(isolated_layout)
    battery.battery_file().write_text(SEED, encoding="utf-8")
    t = isolated_layout / "tasks" / "toy-1"
    t.mkdir()
    (t / "task.toml").write_text(f'id = "toy-1"\nproject = "toy"\nsplit = "heldout"\n[repository]\nrevision = "{rev}"\n')

    def agent(out: Path, model):
        repo = Path(read_json(out / "run.json")["sandbox"])
        (repo / repository.WORK / "results.json").write_text(json.dumps({
            "lessons": [{"title": "x", "lesson": "y"}], "patterns_used": [{"pattern": "P1", "result": "bug"}]}))
        return 0

    out = repository.run("toy", url, rev, mirror, Environment(executor="local"), None, run_id="h1",
                         log=lambda *_: None, launcher=agent)
    rec = read_json(out / "run.json")
    assert rec["task"]["split"] == "heldout" and rec["known_tasks"] == [{"id": "toy-1", "split": "heldout"}]
    assert rec["learning"]["recorded"] is False and "held-out" in rec["learning"]["reason"]
    assert "battery_record" not in rec and battery.load_record() == {}
    assert "toy-1" not in repository.system_prompt(out)


def test_improving_a_pattern_keeps_its_name(isolated_layout):
    battery.battery_file().write_text(SEED, encoding="utf-8")
    battery.add_or_update("battery:waiter-cancelled-after-hand-off", "P1: a change description", "- note: x", ["r1"])
    assert "## P1: Waiter cancelled right after the hand-off" in battery.battery_file().read_text(encoding="utf-8")
