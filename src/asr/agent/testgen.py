"""Stage: generate the test and validate it against the buggy sandbox (with a fix-up loop)."""
from __future__ import annotations

import ast
import json
import re
from typing import Any

from asr.agent.analysis import class_excerpt
from asr.agent.context import AgentContext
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

## Code under test ({main_file})
```python
{source}
```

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

FIX_PROMPT = """The test file you wrote was executed on the buggy code and did not behave as required.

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


def judge_buggy_run(runs: list[PytestRun]) -> tuple[bool, str]:
    """Is this a valid bug-detecting test on the buggy code?"""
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
    if kinds & {ASSERTION, EXCEPTION, TIMEOUT}:
        return True, f"fails on buggy code ({', '.join(sorted(kinds))}) in {len(first.failing)} test(s)"
    return False, f"unexpected failure kinds {kinds}"


def generate_test(ctx: AgentContext, analysis: dict[str, Any], strategy: dict[str, Any]) -> dict[str, Any]:
    sel = ctx.select_skills("test-generation")
    static = analysis["static"]
    model = analysis["model"]
    main_file = analysis["main_file"]
    names = static["mentioned_identifiers"]
    style_file, style = style_reference(ctx, names)
    test_path = ctx.task.tests.generated_test_path
    prompt = PROMPT.format(
        skills=sel.prompt(), test_path=test_path, infra=", ".join(static["test_infrastructure"]) or "pytest",
        title=ctx.task.bug_title, report=ctx.task.bug_report, analysis=json.dumps(model, indent=2),
        strategy=strategy["choice"]["strategy"], plan=strategy["choice"].get("test_plan", ""),
        template=strategy["template"], main_file=main_file,
        source=class_excerpt(ctx.sandbox.read(main_file), names) if main_file else "",
        style_file=style_file, style=style,
        invariants=", ".join(strategy["choice"].get("invariants_to_assert") or model.get("consequences", [])))
    attempts = []
    test_src = extract_code(ctx.ask("test-generation", prompt))
    for attempt in range(1, ctx.config.max_testgen_attempts + 1):
        ctx.sandbox.write(test_path, test_src)
        ctx.save(f"tests/generated-v0-attempt{attempt}.py", test_src)
        runs = ctx.runner.run_repeated(ctx.sandbox.path, [test_path], f"testgen-a{attempt}-buggy",
                                       ctx.config.stability_reruns)
        ok, reason = judge_buggy_run(runs)
        attempts.append({"attempt": attempt, "accepted": ok, "reason": reason,
                         "runs": [r.to_dict() for r in runs], "stability": stability(runs)})
        ctx.log.info(f"test attempt {attempt}: {'ACCEPTED' if ok else 'rejected'} - {reason}", "generate_test")
        if ok:
            ctx.save("tests/generated-v0.py", test_src)
            return {"accepted": True, "test": test_src, "path": test_path, "attempts": attempts,
                    "buggy_runs": [r.to_dict() for r in runs]}
        if attempt == ctx.config.max_testgen_attempts:
            break
        test_src = extract_code(ctx.ask("test-fix", FIX_PROMPT.format(
            problem=reason, output=runs[0].output_tail[-6000:], test=test_src)))
    return {"accepted": False, "test": test_src, "path": test_path, "attempts": attempts}


def test_functions(test_src: str) -> list[str]:
    return re.findall(r"^\s*(?:async\s+)?def\s+(test_\w+)", test_src, re.M)
