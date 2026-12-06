"""Evaluate the agent's final test and repair against the historical (hidden) ground truth.

1. final test on the upstream BUGGY revision (expected: fails)        -> bug detection
2. final test on the upstream FIXED revision (expected: passes)       -> validity on the real fix
3. interruption-safety mutants of the upstream fix (functions changed by the fix):
   kill matrix of the agent's test vs. the hidden upstream tests      -> test strength
4. hidden upstream tests on the agent's REPAIR (expected: pass)       -> repair correctness
5. hidden upstream tests on the buggy revision (expected: fail)       -> oracle sanity check
6. patch comparison (files / functions changed: agent vs upstream)
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from asr.config import Task
from asr.evaluation.oracle import Oracle
from asr.execution.base import Executor
from asr.execution.pytest_runner import PytestRunner, stability
from asr.mutation import MutationEngine, changed_functions, generate_mutants, summarize
from asr.workspace.mirror import Mirror
from asr.workspace.sandbox import Sandbox, create_sandbox, remove_tree


def _verdict_detect(buggy, fixed) -> str:
    if buggy[0].status in ("fail", "timeout") and fixed[0].status == "pass" and \
            stability(buggy)["stable"] and stability(fixed)["stable"]:
        return "detects-bug"
    if fixed[0].status != "pass":
        return "fails-on-fixed"
    if buggy[0].status == "pass":
        return "misses-bug"
    return "inconclusive"


def evaluate(task: Task, oracle: Oracle, mirror: Mirror, executor: Executor, out_dir: Path,
             final_test: str | None, agent_sandbox: Sandbox | None, reruns: int = 3, log=None) -> dict[str, Any]:
    runner = PytestRunner(executor, out_dir / "executions", log=log)
    root = mirror.path.parent / "eval" / out_dir.parent.name
    test_path = task.tests.generated_test_path
    result: dict[str, Any] = {"buggy_revision": oracle.buggy_revision, "fix_revision": oracle.fix_revision,
                              "fix_reference": oracle.fix_reference}
    buggy = create_sandbox(mirror, oracle.buggy_revision, root / "buggy")
    fixed = create_sandbox(mirror, oracle.fix_revision, root / "fixed")
    fix_files = [f for f in mirror.changed_files(oracle.buggy_revision, oracle.fix_revision)]
    src_files = [f for f in fix_files if f.endswith(".py") and not f.startswith(("tests/", "test/"))]
    result["upstream_changed_files"] = fix_files

    # 1-2: agent test on upstream buggy / fixed
    if final_test:
        buggy.write(test_path, final_test)
        fixed.write(test_path, final_test)
        b = runner.run_repeated(buggy.path, [test_path], "agent-test-on-upstream-buggy", reruns)
        f = runner.run_repeated(fixed.path, [test_path], "agent-test-on-upstream-fixed", reruns)
        result["agent_test"] = {"on_buggy": [r.brief() for r in b], "on_fixed": [r.brief() for r in f],
                                "verdict": _verdict_detect(b, f),
                                "fixed_failures": [o.__dict__ for o in f[0].failing]}
    # 3: mutants of the upstream fix
    mutants = []
    scope = {}
    for sf in src_files:
        old = mirror.show(oracle.buggy_revision, sf)
        new = fixed.read(sf)
        fns = changed_functions(old, new)
        scope[sf] = sorted(fns)
        mutants += generate_mutants(new, sf, functions=fns)
    for i, m in enumerate(mutants, 1):
        m.id = f"U{i:02d}"
    engine = MutationEngine(runner)
    matrix: dict[str, Any] = {"scope": scope, "mutants": [m.to_dict() for m in mutants]}
    if final_test and mutants:
        res = engine.evaluate(fixed.path, mutants, [test_path], "upstream-mutant-agent-test")
        matrix["agent_test"] = {"summary": summarize(res), "results": [r.to_dict() for r in res]}
    if oracle.hidden_tests and mutants:
        fixed.file(test_path).unlink(missing_ok=True)
        res = engine.evaluate(fixed.path, mutants, oracle.hidden_tests, "upstream-mutant-hidden-tests")
        matrix["hidden_tests"] = {"summary": summarize(res), "results": [r.to_dict() for r in res]}
    result["upstream_mutation"] = matrix

    # 4-5: hidden tests on agent repair and on buggy
    if oracle.hidden_tests:
        sanity = create_sandbox(mirror, oracle.buggy_revision, root / "hidden-on-buggy")
        for hf in oracle.hidden_test_files:
            sanity.write(hf, mirror.show(oracle.fix_revision, hf))
        s = runner.run(sanity.path, oracle.hidden_tests, "hidden-tests-on-buggy")
        result["hidden_tests_on_buggy"] = {"status": s.status, "brief": s.brief(),
                                           "oracle_valid": s.status in ("fail", "timeout")}
        if agent_sandbox is not None:
            rep = agent_sandbox.copy_to(root / "agent-repair")
            rep.file(test_path).unlink(missing_ok=True)
            for hf in oracle.hidden_test_files:
                rep.write(hf, mirror.show(oracle.fix_revision, hf))
            runs = runner.run_repeated(rep.path, oracle.hidden_tests, "hidden-tests-on-agent-repair", reruns)
            result["hidden_tests_on_agent_repair"] = {
                "statuses": [r.status for r in runs], "brief": runs[0].brief(),
                "passed": runs[0].status == "pass" and stability(runs)["stable"],
                "failures": [{"nodeid": o.nodeid, "kind": o.kind, "message": o.message[:1500]} for o in runs[0].failing]}
            agent_files = [f for f in agent_sandbox.changed_files("base") if f != test_path]
            agent_fns = {}
            for af in agent_files:
                if af.endswith(".py"):
                    agent_fns[af] = sorted(changed_functions(agent_sandbox.show("base", af), agent_sandbox.read(af)))
            result["patch_comparison"] = {
                "agent_files": agent_files, "upstream_source_files": src_files,
                "agent_functions": agent_fns, "upstream_functions": scope,
                "same_functions": all(set(agent_fns.get(f, [])) == set(scope.get(f, [])) for f in set(scope) | set(agent_fns)),
                "upstream_diff": mirror.diff(oracle.buggy_revision, oracle.fix_revision, *src_files)}
    remove_tree(root)
    return result
