"""Stage: mutation-guided test improvement (adaptivity level B).

generate mutants of the *agent's repaired code* -> run the test -> analyse survivors ->
choose an improvement strategy -> refine the test -> re-validate (buggy must fail, repaired
must pass, previously killed mutants must stay killed) -> accept or reject, with reasons.
"""
from __future__ import annotations

import json
from typing import Any

from asr.agent.context import AgentContext
from asr.agent.testgen import judge_buggy_run
from asr.agent.validity import Expectation
from asr.execution.pytest_runner import stability
from asr.llm.parsing import code_blocks, extract_json
from asr.mutation import MutationEngine, changed_functions, generate_mutants, summarize
from asr.mutation.engine import KILLED, SURVIVED, mutant_diff

PROMPT = """{skills}

# Task
A test was generated for the bug below and the library was repaired. The test passes on the repaired
code and fails on the buggy code. Mutation testing with interruption-safety operators on the repaired
code shows that some mutants SURVIVE: the test still passes although a safety mechanism was removed.

## Bug report
### {title}
{report}

## Current test (`{test_path}`)
```python
{test}
```

## Repaired code under test (`{file}`, functions in mutation scope)
```python
{code}
```

## Surviving mutants
{survivors}

## Killed mutants (must stay killed)
{killed}
{feedback}
# Output
1. A ```json block: {{"analysis": [{{"mutant": "<id>", "verdict": "test-gap" | "equivalent" | "out-of-scope",
   "reason": "...", "strategy": "<improvement strategy name or null>"}}]}}
   Use "equivalent" only if removing the mechanism cannot change observable behaviour in ANY scenario;
   "out-of-scope" if killing it needs a scenario unrelated to the bug report.
2. If at least one verdict is "test-gap": the COMPLETE improved test file in ONE ```python block.
   Keep every existing assertion that detects the bug; add tests/assertions for the missing property.
"""


def _scope_source(source: str, functions: set[str]) -> str:
    import ast
    lines = source.splitlines()
    tree = ast.parse(source)
    out = []

    def visit(node, prefix=""):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = prefix + child.name
                if q in functions:
                    out.append(f"# {q} (lines {child.lineno}-{child.end_lineno})\n" +
                               "\n".join(lines[child.lineno - 1:child.end_lineno]))
                visit(child, q + ".")
            elif isinstance(child, ast.ClassDef):
                visit(child, prefix + child.name + ".")
    visit(tree)
    return "\n\n".join(out) or "\n".join(lines[:200])


def mutation_scope(ctx: AgentContext, analysis: dict[str, Any], repair: dict[str, Any]) -> dict[str, set[str]]:
    scope: dict[str, set[str]] = {}
    for f in repair["changed_files"]:
        if not f.endswith(".py"):
            continue
        try:
            base = ctx.sandbox.show("base", f)
        except RuntimeError:
            base = ""
        scope[f] = changed_functions(base, ctx.sandbox.read(f))
    for loc in analysis["model"].get("suspected_locations", []) or []:
        f, fn = loc.get("file"), loc.get("function")
        if f and fn and ctx.sandbox.exists(f):
            scope.setdefault(f, set()).add(fn)
    return scope


def _mutants(ctx: AgentContext, scope: dict[str, set[str]]):
    out = []
    for f, fns in scope.items():
        out += generate_mutants(ctx.sandbox.read(f), f, functions=fns)
    for i, m in enumerate(out, 1):
        m.id = f"M{i:02d}"
    return out


def _run_mutants(ctx, engine, mutants, test_path, label, notes):
    results = engine.evaluate(ctx.sandbox.path, mutants, [test_path], label)
    for r in results:
        if r.mutant.id in notes and r.status == SURVIVED:
            r.note = notes[r.mutant.id]
    return results


def improve_test(ctx: AgentContext, analysis: dict[str, Any], test: dict[str, Any],
                 repair: dict[str, Any]) -> dict[str, Any]:
    sel = ctx.select_skills("improvement")
    hints_skill = ctx.skills.get("test-evaluation-mutation")
    hints = hints_skill.data("improvement-strategies.toml") if hints_skill else {}
    test_path = test["path"]
    current = test["test"]
    scope = mutation_scope(ctx, analysis, repair)
    mutants = _mutants(ctx, scope)
    ctx.save("mutation/agent-mutants.json", [m.to_dict() for m in mutants])
    ctx.log.info(f"{len(mutants)} mutant(s) of the repaired code in scope "
                 f"{ {f: sorted(v) for f, v in scope.items()} }", "improve")
    engine = MutationEngine(ctx.runner)
    notes: dict[str, str] = {}
    results = _run_mutants(ctx, engine, mutants, test_path, "v0", notes)
    history = [{"version": 0, "event": "initial", "summary": summarize(results),
                "results": [r.to_dict() for r in results]}]
    ctx.log.info(f"v0 mutation: {summarize(results)}", "improve")
    feedback = ""
    version = 0
    for it in range(1, ctx.config.max_improvement_iterations + 1):
        survivors = [r for r in results if r.status == SURVIVED and r.mutant.id not in notes]
        if not survivors:
            break
        sources = {f: ctx.sandbox.read(f) for f in scope}
        surv_text = "\n".join(
            f"### {r.mutant.id} - operator `{r.mutant.operator}` in `{r.mutant.function}` line {r.mutant.line}\n"
            f"Property probed: {r.mutant.description}\n"
            f"Suggested strategies: {hints.get('operators', {}).get(r.mutant.operator, {}).get('strategies', [])} - "
            f"{hints.get('operators', {}).get(r.mutant.operator, {}).get('hint', '')}\n"
            f"```diff\n{mutant_diff(r.mutant, sources[r.mutant.file])}```" for r in survivors)
        killed_text = ", ".join(f"{r.mutant.id} ({r.mutant.operator})" for r in results if r.status == KILLED) or "none"
        main = next(iter(scope))
        prompt = PROMPT.format(skills=sel.prompt(), title=ctx.task.bug_title, report=ctx.task.bug_report,
                               test_path=test_path, test=current, file=main,
                               code=_scope_source(sources[main], scope[main]), survivors=surv_text,
                               killed=killed_text, feedback=feedback)
        reply = ctx.ask("improve", prompt)
        try:
            verdicts = extract_json(reply).get("analysis", [])
        except ValueError:
            verdicts = []
        for v in verdicts:
            if v.get("verdict") in ("equivalent", "out-of-scope"):
                notes[v.get("mutant")] = f"claimed-{'equivalent' if v['verdict'] == 'equivalent' else 'out-of-scope'}: {v.get('reason', '')}"
        blocks = code_blocks(reply, "python")
        entry: dict[str, Any] = {"iteration": it, "survivors": [r.mutant.id for r in survivors], "verdicts": verdicts}
        if not blocks:
            entry.update(event="no-change", reason="model proposed no test change (all survivors claimed equivalent/out-of-scope)")
            for r in results:
                if r.mutant.id in notes and r.status == SURVIVED:
                    r.note = notes[r.mutant.id]
            history.append(entry)
            ctx.log.info(f"iteration {it}: no test change proposed", "improve")
            break
        candidate = max(blocks, key=len)
        ctx.save(f"tests/candidate-it{it}.py", candidate)
        # re-validate: buggy (baseline copy) must fail, repaired must pass, kills must not regress
        ctx.baseline.write(test_path, candidate)
        try:
            buggy_runs = ctx.runner.run_repeated(ctx.baseline.path, [test_path], f"improve-it{it}-buggy",
                                                 ctx.config.stability_reruns)
        finally:
            ctx.baseline.file(test_path).unlink(missing_ok=True)
        # the refined test must still fail for the right reason (same validity gate as test generation)
        detect_ok, detect_reason = judge_buggy_run(buggy_runs, candidate, test_path,
                                                   Expectation.from_dict(test.get("expectation")))
        ctx.sandbox.write(test_path, candidate)
        rep_runs = ctx.runner.run_repeated(ctx.sandbox.path, [test_path], f"improve-it{it}-repaired",
                                           ctx.config.stability_reruns)
        rep_ok = rep_runs[0].status == "pass" and stability(rep_runs)["stable"]
        new_results = _run_mutants(ctx, engine, mutants, test_path, f"v{version + 1}", notes) if detect_ok and rep_ok else []
        old_killed = {r.mutant.id for r in results if r.status == KILLED}
        new_killed = {r.mutant.id for r in new_results if r.status == KILLED}
        reasons = []
        if not detect_ok:
            reasons.append(f"lost bug detection on buggy code: {detect_reason}")
        if not rep_ok:
            reasons.append(f"does not pass reliably on repaired code: {[r.status for r in rep_runs]}")
        if new_results and not old_killed <= new_killed:
            reasons.append(f"previously killed mutants now survive: {sorted(old_killed - new_killed)}")
        if new_results and not new_killed - old_killed:
            reasons.append("no additional mutant killed")
        accepted = not reasons
        entry.update(event="accepted" if accepted else "rejected", reasons=reasons,
                     buggy=[r.status for r in buggy_runs], repaired=[r.status for r in rep_runs],
                     newly_killed=sorted(new_killed - old_killed),
                     summary=summarize(new_results) if new_results else None,
                     results=[r.to_dict() for r in new_results])
        history.append(entry)
        if accepted:
            version += 1
            current = candidate
            results = new_results
            ctx.save(f"tests/generated-v{version}.py", current)
            feedback = ""
            ctx.log.info(f"iteration {it}: ACCEPTED v{version}, newly killed {sorted(new_killed - old_killed)}; "
                         f"{summarize(results)}", "improve")
        else:
            ctx.sandbox.write(test_path, current)
            feedback = ("\n## Feedback on your previous attempt (rejected)\n" + "\n".join(f"- {r}" for r in reasons) +
                        "\n")
            ctx.log.info(f"iteration {it}: rejected - {'; '.join(reasons)}", "improve")
    ctx.sandbox.write(test_path, current)
    for r in results:
        if r.mutant.id in notes and r.status == SURVIVED:
            r.note = notes[r.mutant.id]
    final = {"final_version": version, "final_test": current, "scope": {f: sorted(v) for f, v in scope.items()},
             "mutants": [m.to_dict() for m in mutants], "final_results": [r.to_dict() for r in results],
             "final_summary": summarize(results), "history": history}
    ctx.save("mutation/agent-improvement.json", final)
    ctx.save("tests/final_test.py", current)
    return final
