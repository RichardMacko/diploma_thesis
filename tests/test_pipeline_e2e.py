"""End-to-end run of the real pipeline on a toy repository: real git, real sandboxes, real pytest
executions (local executor), real mutants and hidden evaluation. Only the LLM is scripted."""
import json
import textwrap

from asr.config import RunConfig
from asr.llm.scripted import ScriptedProvider
from asr.pipeline import run_experiment
from asr.records import list_runs
from asr.util import read_json
from conftest import git

BUGGY = textwrap.dedent('''\
    import asyncio


    class Pool:
        def __init__(self, size=1):
            self.available = size

        async def run(self, job):
            self.available -= 1
            await job()
            self.available += 1
''')
FIXED = BUGGY.replace("        await job()\n        self.available += 1\n",
                      "        try:\n            await job()\n        finally:\n            self.available += 1\n")
assert FIXED != BUGGY
HIDDEN_TEST = textwrap.dedent('''\
    import asyncio
    from pool import Pool


    def test_cancel_releases():
        async def main():
            pool = Pool()
            ev = asyncio.Event()
            async def job():
                ev.set()
                await asyncio.sleep(10)
            t = asyncio.ensure_future(pool.run(job))
            await ev.wait()
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)
            assert pool.available == 1
        asyncio.run(main())
''')
EXISTING_TEST = 'import asyncio\nfrom pool import Pool\n\n\ndef test_run():\n    async def job():\n        pass\n    p = Pool()\n    asyncio.run(p.run(job))\n    assert p.available == 1\n'

WEAK_TEST = textwrap.dedent('''\
    import asyncio
    from pool import Pool


    def test_cancelled_job_releases_slot():
        async def main():
            pool = Pool(1)
            started = asyncio.Event()
            async def job():
                started.set()
                await asyncio.sleep(10)
            task = asyncio.ensure_future(pool.run(job))
            await started.wait()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            assert pool.available == 1, "resource-released: slot leaked"
        asyncio.run(main())
''')
STRONG_TEST = WEAK_TEST.replace('''        try:
            await task
        except asyncio.CancelledError:
            pass
''', '''        cancelled = False
        try:
            await task
        except asyncio.CancelledError:
            cancelled = True
        assert cancelled, "cancellation-propagated: CancelledError swallowed"
''')
assert STRONG_TEST != WEAK_TEST
REPAIR = {"rationale": "release the slot on every exit path",
          "edits": [{"file": "pool.py", "search": "        await job()\n        self.available += 1\n",
                     "replace": "        try:\n            await job()\n        except BaseException:\n            self.available += 1\n            raise\n        else:\n            self.available += 1\n"}]}


def fenced(lang, text):
    return f"```{lang}\n{text}\n```"


def setup_toy(root):
    up = root / "upstream"
    up.mkdir()
    git(up, "init", "-q")
    (up / "pool.py").write_text(BUGGY)
    (up / "tests").mkdir()
    (up / "tests" / "test_existing.py").write_text(EXISTING_TEST)
    git(up, "add", "-A"); git(up, "commit", "-qm", "buggy")
    buggy = git(up, "rev-parse", "HEAD")
    (up / "pool.py").write_text(FIXED)
    (up / "tests" / "test_hidden.py").write_text(HIDDEN_TEST)
    git(up, "add", "-A"); git(up, "commit", "-qm", "fix")
    fix = git(up, "rev-parse", "HEAD")
    tdir = root / "tasks" / "toy-pool"
    tdir.mkdir()
    (tdir / "task.toml").write_text(textwrap.dedent(f'''\
        id = "toy-pool"
        project = "toy"
        [repository]
        url = "{up.as_posix()}"
        revision = "{buggy}"
        [bug]
        title = "Pool.run() leaks a slot when the job is cancelled"
        report = "If the task running `Pool.run()` is cancelled while the job awaits, `available` is never restored."
        [environment]
        executor = "local"
        env = {{ PYTHONPATH = "{{work}}" }}
        timeout_seconds = 60
        [tests]
        generated_test_path = "tests/test_asr_generated.py"
        regression = ["tests/test_existing.py"]
        '''))
    odir = root / "oracle" / "toy-pool"
    odir.mkdir()
    (odir / "oracle.toml").write_text(textwrap.dedent(f'''\
        task = "toy-pool"
        buggy_revision = "{buggy}"
        fix_revision = "{fix}"
        hidden_test_files = ["tests/test_hidden.py"]
        hidden_tests = ["tests/test_hidden.py::test_cancel_releases"]
        '''))
    return up


def script():
    analysis = {"trigger": "cancellation", "timing": "during", "resource": "pool slot",
                "consequences": ["resource-released", "cancellation-propagated"], "invariants": ["slot restored"],
                "suspected_locations": [{"file": "pool.py", "function": "Pool.run", "reason": "no finally"}],
                "observable_state": "pool.available", "facts": [], "hypotheses": [], "summary": "leak"}
    improve = (fenced("json", json.dumps({"analysis": [{"mutant": "M02", "verdict": "test-gap", "reason": "no propagation check",
                                                         "strategy": "assert-cancellation-propagated"}]}))
               + "\n" + fenced("python", STRONG_TEST))
    return {
        "analysis": [fenced("json", json.dumps(analysis))],
        "strategy": [fenced("json", json.dumps({"strategy": "cancel-at-await-point", "rationale": "cancel while job awaits",
                                                "rejected": [], "invariants_to_assert": ["resource-released"],
                                                "test_plan": "start, cancel, check"}))],
        "test-generation": [fenced("python", "import missing_module\n" + WEAK_TEST)],
        "test-fix": [fenced("python", WEAK_TEST)],
        "repair": [fenced("json", json.dumps(REPAIR))],
        "improve": [improve],
        "review": [fenced("json", json.dumps({"restored_invariants": ["resource-released"], "confidence": "medium"}))],
    }


def test_full_pipeline_on_toy_repository(isolated_layout):
    up = setup_toy(isolated_layout)
    provider = ScriptedProvider(script())
    cfg = RunConfig(provider="scripted", stability_reruns=2, max_improvement_iterations=2)
    out = run_experiment("toy-pool", cfg, run_id="e2e-run", echo=None, provider=provider)
    run = read_json(out / "run.json")
    ev = read_json(out / "evaluation.json")
    assert run["status"] == "agent-completed", run.get("error")
    o = run["outcome"]
    # test generation: first attempt rejected (broken import), fix-up accepted
    attempts = run["agent"]["test_generation"]["attempts"]
    assert [a["accepted"] for a in attempts] == [False, True]
    assert o["test_reproduces_bug"] and o["repair_validated"]
    # level B: the weak test misses swallow-cancellation, the refinement kills it
    hist = run["agent"]["improvement"]["history"]
    assert hist[0]["summary"]["survived"] >= 1
    assert hist[1]["event"] == "accepted" and hist[1]["newly_killed"]
    assert o["improvements_accepted"] == 1 and o["mutation_score"] == 1.0
    assert o["regression_status"] == "clean"
    # hidden evaluation
    s = ev["summary"]
    assert s["agent_test_verdict"] == "detects-bug"
    assert s["hidden_tests_pass_on_agent_repair"] is True and s["oracle_valid"] is True
    assert ev["upstream_mutation"]["agent_test"]["summary"]["killed"] >= 1
    # records, transcript, shadow commit, upstream untouched
    assert (out / "report.md").exists() and len(list((out / "llm").glob("*.json"))) == 7
    assert git(out, "log", "--format=%s", "-1").startswith("Experiment e2e-run")
    assert (up / "pool.py").read_text() == FIXED
    assert not any("oracle" in p for _, p in provider.requests)
    assert "f6a15" not in json.dumps(provider.requests)
    assert list_runs()[0]["run_id"] == "e2e-run"


def test_replay_reproduces_the_run(isolated_layout):
    setup_toy(isolated_layout)
    cfg = RunConfig(provider="scripted", stability_reruns=1, max_improvement_iterations=2)
    run_experiment("toy-pool", cfg, run_id="orig", echo=None, provider=ScriptedProvider(script()))
    out = run_experiment("toy-pool", RunConfig(provider="replay", replay_from="orig", stability_reruns=1,
                                               max_improvement_iterations=2), run_id="replayed", echo=None)
    a, b = read_json(isolated_layout / "workspace/projects/toy/shadow/experiments/orig/run.json"), read_json(out / "run.json")
    assert b["provider"]["provider"] == "replay"
    assert a["outcome"] == b["outcome"]


def test_malformed_repair_answer_is_a_failed_attempt_not_a_crash(isolated_layout):
    """F4 finding: a repair answer with an edit lacking "file" crashed the experiment (KeyError)."""
    setup_toy(isolated_layout)
    s = script()
    s["repair"] = [fenced("json", json.dumps({"rationale": "x", "edits": [{"search": "a", "replace": "b"}]}))]
    s["repair-retry"] = [fenced("json", json.dumps(REPAIR))]
    cfg = RunConfig(provider="scripted", stability_reruns=1, max_improvement_iterations=1)
    out = run_experiment("toy-pool", cfg, run_id="bad-edit", echo=None, provider=ScriptedProvider(s), )
    run = read_json(out / "run.json")
    assert run["status"] == "agent-completed", run.get("error")
    attempts = run["agent"]["repair"]["attempts"]
    assert "needs file" in attempts[0]["problem"] and attempts[1]["problem"] is None
    from asr.agent.repair import _reply
    assert _reply("no json here")["_error"] and _reply('{"edits": "x"}')["_error"]
