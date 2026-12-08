"""Stage: generate the test and validate it against the buggy sandbox (with a fix-up loop)."""
from __future__ import annotations

import ast
import json
import re
from typing import Any

from asr.agent.analysis import source_context
from asr.agent.context import AgentContext
from asr.agent.validity import Expectation, judge_failures, predicted_exceptions, state_identifiers
from asr.execution.pytest_runner import ASSERTION, EXCEPTION, TEST_ERROR, TIMEOUT, PytestRun, stability
from asr.llm.parsing import extract_code

PROMPT = """{skills}

# Task
Write a pytest test file that reproduces the bug below. It will be saved as `{test_path}` inside the
repository and run with the project's own test configuration ({infra}).

## Bug report
### {title}
{report}

## Analysis
```json
{analysis}
```

## Chosen strategy: {strategy}
{plan}
Template:
```python
{template}
```

## Code under test
{source}

## Conventions of the existing tests ({style_file})
```python
{style}
```

# Requirements
- The test MUST fail on the current (buggy) code because the invariant is violated, and pass once the bug is fixed.
- Assert the invariants {invariants} explicitly, with assertion messages naming the invariant.
- Use only public APIs and fixtures that exist. No sleeps, no network.
- Output the COMPLETE test file in ONE ```python block, nothing else after it.
"""

FIX_PROMPT = """# Bug the test must reproduce
### {title}
{report}

# The test file you wrote was executed on the buggy code and did not behave as required.

Problem: {problem}

Execution output (tail):
```
{output}
```

Current test file:
```python
{test}
```

Fix the test file. It must fail on the buggy code *because the invariant is violated* (assertion failure
or the expected exception), not because of an error in the test itself. Output the COMPLETE corrected file
in ONE ```python block.
"""


def style_reference(ctx: AgentContext, component_names: list[str]) -> tuple[str, str]:
    path = ctx.task.tests.style_reference
    if not path or not ctx.sandbox.exists(path):
        return "(none)", "(no reference test file)"
    src = ctx.sandbox.read(path)
    head = "\n".join(src.splitlines()[:40])
    tree = ast.parse(src)
    lines = src.splitlines()
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and any(n.split(".")[0] in node.name for n in component_names):
            body = "\n".join(lines[node.lineno - 1:node.end_lineno])
            return path, head + "\n\n...\n\n" + "\n".join(body.splitlines()[:120])
    return path, head


def judge_buggy_run(runs: list[PytestRun], test_src: str | None = None, test_path: str | None = None,
                    expect: Expectation | set[str] | None = None) -> tuple[bool, str]:
    """Is this a valid bug-detecting test on the buggy code? With ``test_src``/``test_path`` every
    failure must also be a bug signal (``asr.agent.validity``), not an error of the test itself."""
    st = stability(runs)
    first = runs[0]
    if not st["stable"]:
        return False, f"flaky on buggy code: statuses {st['statuses']}, flaky tests {st['flaky_tests']}"
    if first.status == "collection-error":
        return False, "the test file could not be collected (import/syntax/collection error)"
    if first.status in ("no-tests", "error"):
        return False, f"pytest status '{first.status}' - no test executed"
    if first.status == "pass":
        return False, "the test PASSED on the buggy code, so it does not reproduce the bug"
    kinds = first.failure_kinds()
    if TEST_ERROR in kinds:
        bad = [o.nodeid for o in first.failing if o.kind == TEST_ERROR]
        return False, f"failure caused by an error in the test itself (e.g. NameError/TypeError/missing fixture) in {bad}"
    if not kinds & {ASSERTION, EXCEPTION, TIMEOUT}:
        return False, f"unexpected failure kinds {kinds}"
    if test_src is not None and test_path:
        ok, bad = judge_failures(first.outcomes, test_path, test_src, expect if expect is not None else set())
        if not ok:
            more = f" (and {len(bad) - 3} more)" if len(bad) > 3 else ""
            return False, ("the test fails, but not because the invariant is violated: " + "; ".join(bad[:3]) + more
                           + ". Fix the test so that it fails only through its invariant assertions.")
    return True, f"fails on buggy code ({', '.join(sorted(kinds))}) in {len(first.failing)} test(s)"


def run_on_buggy(ctx: AgentContext, test_src: str, test_path: str, label: str,
                 expect: Expectation) -> tuple[bool, str, list[PytestRun]]:
    """Run the test once; only a test that passes the gate is re-run for stability (a rejected
    test is rejected after one run, which saves ``stability_reruns - 1`` executions)."""
    runs = [ctx.runner.run(ctx.sandbox.path, [test_path], f"{label}#1")]
    ok, reason = judge_buggy_run(runs, test_src, test_path, expect)
    if ok and ctx.config.stability_reruns > 1:
        runs += [ctx.runner.run(ctx.sandbox.path, [test_path], f"{label}#{i}")
                 for i in range(2, ctx.config.stability_reruns + 1)]
        ok, reason = judge_buggy_run(runs, test_src, test_path, expect)
    return ok, reason, runs


def predicted_for(ctx: AgentContext, analysis: dict[str, Any]) -> set[str]:
    return predicted_exceptions(ctx.task.bug_title, ctx.task.bug_report, json.dumps(analysis.get("model", {})))


def _strings(v: Any) -> list[str]:
    return [x for x in (v if isinstance(v, list) else [v] if v else []) if isinstance(x, str) and x.strip()]


def expectation_for(ctx: AgentContext, analysis: dict[str, Any], strategy: dict[str, Any] | None = None) -> Expectation:
    """What the test must demonstrate: exceptions the report/analysis predict, the invariants the
    strategy chose (plus the analysis' consequences/invariants) and the observable state."""
    model = analysis.get("model") or {}
    choice = (strategy or {}).get("choice") or {}
    invariants = list(dict.fromkeys(_strings(choice.get("invariants_to_assert")) + _strings(model.get("consequences"))
                                    + _strings(model.get("invariants"))))
    state = state_identifiers(*_strings(model.get("observable_state")), *_strings(model.get("invariants")))
    return Expectation(predicted_for(ctx, analysis), invariants, state)


def generate_test(ctx: AgentContext, analysis: dict[str, Any], strategy: dict[str, Any]) -> dict[str, Any]:
    sel = ctx.select_skills("test-generation")
    static = analysis["static"]
    model = analysis["model"]
    names = static["mentioned_identifiers"]
    style_file, style = style_reference(ctx, names)
    test_path = ctx.task.tests.generated_test_path
    expect = expectation_for(ctx, analysis, strategy)
    prompt = PROMPT.format(
        skills=sel.prompt(), test_path=test_path, infra=", ".join(static["test_infrastructure"]) or "pytest",
        title=ctx.task.bug_title, report=ctx.task.bug_report, analysis=json.dumps(model, indent=2),
        strategy=strategy["choice"]["strategy"], plan=strategy["choice"].get("test_plan", ""),
        template=strategy["template"],
        source=source_context(ctx, analysis.get("context_files") or [analysis["main_file"]], names),
        style_file=style_file, style=style,
        invariants=", ".join(strategy["choice"].get("invariants_to_assert") or model.get("consequences", [])))
    attempts = []
    test_src = extract_code(ctx.ask("test-generation", prompt))
    for attempt in range(1, ctx.config.max_testgen_attempts + 1):
        ctx.sandbox.write(test_path, test_src)
        ctx.save(f"tests/generated-v0-attempt{attempt}.py", test_src)
        ok, reason, runs = run_on_buggy(ctx, test_src, test_path, f"testgen-a{attempt}-buggy", expect)
        attempts.append({"attempt": attempt, "accepted": ok, "reason": reason,
                         "runs": [r.to_dict() for r in runs], "stability": stability(runs)})
        ctx.log.info(f"test attempt {attempt}: {'ACCEPTED' if ok else 'rejected'} - {reason}", "generate_test")
        if ok:
            ctx.save("tests/generated-v0.py", test_src)
            return {"accepted": True, "test": test_src, "path": test_path, "attempts": attempts,
                    "expectation": expect.to_dict(), "buggy_runs": [r.to_dict() for r in runs]}
        if attempt == ctx.config.max_testgen_attempts:
            break
        test_src = extract_code(ctx.ask("test-fix", FIX_PROMPT.format(
            title=ctx.task.bug_title, report=ctx.task.bug_report, problem=reason, output=runs[0].output_tail[-6000:], test=test_src)))
    return {"accepted": False, "test": test_src, "path": test_path, "attempts": attempts,
            "expectation": expect.to_dict()}


def test_functions(test_src: str) -> list[str]:
    return re.findall(r"^\s*(?:async\s+)?def\s+(test_\w+)", test_src, re.M)


def revise_test(ctx: AgentContext, analysis: dict[str, Any], test: dict[str, Any], problem: str) -> dict[str, Any]:
    """Second chance for an accepted test that the repair stage found invalid (bounded by
    ``RunConfig.max_test_revisions``). The model gets the repair stage's diagnosis; the revised test
    must pass the same gate on the buggy code."""
    test_path = test["path"]
    expect = (Expectation.from_dict(test["expectation"]) if test.get("expectation")
              else expectation_for(ctx, analysis))
    ctx.sandbox.restore("base")
    last = (test.get("buggy_runs") or [{}])[0].get("output_tail", "")
    src, attempts = test["test"], []
    for attempt in range(1, 3):
        src = extract_code(ctx.ask("test-fix", FIX_PROMPT.format(title=ctx.task.bug_title, report=ctx.task.bug_report, problem=problem, output=last[-6000:], test=src)))
        ctx.sandbox.write(test_path, src)
        ctx.save(f"tests/revised-attempt{attempt}.py", src)
        ok, reason, runs = run_on_buggy(ctx, src, test_path, f"testrev-a{attempt}-buggy", expect)
        attempts.append({"attempt": attempt, "accepted": ok, "reason": reason, "runs": [r.to_dict() for r in runs]})
        ctx.log.info(f"test revision {attempt}: {'ACCEPTED' if ok else 'rejected'} - {reason}", "repair")
        if ok:
            ctx.save("tests/generated-v0.py", src)
            return {"accepted": True, "test": src, "path": test_path, "attempts": attempts, "problem": problem,
                    "buggy_runs": [r.to_dict() for r in runs]}
        problem, last = reason, runs[0].output_tail
    ctx.sandbox.restore("base")
    ctx.sandbox.write(test_path, test["test"])
    return {"accepted": False, "test": src, "path": test_path, "attempts": attempts, "problem": problem}
