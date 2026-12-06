"""Stage: generate and apply a repair (search/replace edits), validate with the generated test."""
from __future__ import annotations

import json
from typing import Any

from asr.agent.context import AgentContext
from asr.execution.pytest_runner import stability
from asr.llm.parsing import EditError, apply_edits, extract_json

PROMPT = """{skills}

# Task
Repair the bug below with the smallest correct change to the library code.

## Bug report
### {title}
{report}

## Analysis
```json
{analysis}
```

## Failing test (`{test_path}`) - written to reproduce the bug
```python
{test}
```

## Result of the test on the current code
```
{failure}
```

## File `{main_file}` (full content)
```python
{source}
```

# Output
Return ONE JSON object in a ```json block:
{{"rationale": "<which invariant is restored and how>",
  "edits": [{{"file": "{main_file}", "search": "<exact existing text, unique in the file, including indentation>",
              "replace": "<new text>"}}]}}
Rules: edit only library code (never tests); every "search" string must match the file exactly once;
keep unrelated code unchanged.
"""

RETRY = """Your previous repair did not succeed.

Problem: {problem}

{details}

Previous edits:
```json
{edits}
```

Current content of `{main_file}` (your previous edits were reverted):
```python
{source}
```

Return a corrected JSON object in the same format (rationale + edits).
"""


def generate_repair(ctx: AgentContext, analysis: dict[str, Any], test: dict[str, Any]) -> dict[str, Any]:
    sel = ctx.select_skills("repair")
    main_file = analysis["main_file"]
    test_path = test["path"]
    buggy = test["buggy_runs"][0]
    prompt = PROMPT.format(skills=sel.prompt(), title=ctx.task.bug_title, report=ctx.task.bug_report,
                           analysis=json.dumps(analysis["model"], indent=2), test_path=test_path, test=test["test"],
                           failure=buggy["output_tail"][-5000:], main_file=main_file,
                           source=ctx.sandbox.read(main_file))
    attempts = []
    reply = _reply(ctx.ask("repair", prompt))
    for attempt in range(1, ctx.config.max_repair_attempts + 1):
        ctx.sandbox.restore("base")
        ctx.sandbox.write(test_path, test["test"])
        edits = reply["edits"]
        problem, details = reply.get("_error"), ""
        if problem:
            pass
        elif any(str(e.get("file") or "").startswith("tests/") or e.get("file") == test_path for e in edits):
            problem = "edits touch test files; only library code may be changed"
        else:
            # a malformed edit (no "file") is reported by apply_edits as a failed attempt, never a crash
            files = {e["file"]: ctx.sandbox.read(e["file"]) for e in edits
                     if isinstance(e.get("file"), str) and e["file"] and ctx.sandbox.exists(e["file"])}
            try:
                new = apply_edits(files, edits)
            except EditError as exc:
                problem = f"edit could not be applied: {exc}"
            else:
                for f, src in new.items():
                    try:
                        compile(src, f, "exec")
                    except SyntaxError as exc:
                        problem = f"syntax error after edit in {f}: {exc}"
                    ctx.sandbox.write(f, src)
        runs = []
        if not problem:
            runs = ctx.runner.run_repeated(ctx.sandbox.path, [test_path], f"repair-a{attempt}-repaired",
                                           ctx.config.stability_reruns)
            st = stability(runs)
            if runs[0].status != "pass" or not st["stable"]:
                problem = f"the reproducing test does not pass reliably on the repaired code ({[r.status for r in runs]})"
                details = "Test output (tail):\n```\n" + runs[0].output_tail[-5000:] + "\n```"
        patch = ctx.sandbox.diff("base", exclude=[test_path])
        attempts.append({"attempt": attempt, "rationale": reply.get("rationale"), "edits": edits,
                         "problem": problem, "patch": patch, "runs": [r.to_dict() for r in runs]})
        ctx.save(f"patches/repair-attempt{attempt}.diff", patch)
        ctx.log.info(f"repair attempt {attempt}: {'OK' if not problem else problem[:160]}", "repair")
        if not problem:
            ctx.save("patches/repair.diff", patch)
            return {"accepted": True, "patch": patch, "rationale": reply.get("rationale"), "attempts": attempts,
                    "changed_files": [f for f in ctx.sandbox.changed_files("base") if f != test_path]}
        if attempt == ctx.config.max_repair_attempts:
            break
        ctx.sandbox.restore("base")
        ctx.sandbox.write(test_path, test["test"])
        reply = _reply(ctx.ask("repair-retry", RETRY.format(
            problem=problem, details=details, edits=json.dumps(edits, indent=2), main_file=main_file,
            source=ctx.sandbox.read(main_file))))
    ctx.sandbox.restore("base")
    ctx.sandbox.write(test_path, test["test"])
    return {"accepted": False, "attempts": attempts, "patch": "", "changed_files": []}


def _reply(text: str) -> dict:
    """The model's repair answer as ``{"edits": [dict, ...], "rationale": ...}``. Unparseable or
    malformed answers become a failed attempt (``_error``) instead of crashing the experiment."""
    try:
        data = extract_json(text)
    except ValueError:
        return {"edits": [], "rationale": None, "_error": "the answer contained no JSON object"}
    if not isinstance(data, dict):
        return {"edits": [], "rationale": None, "_error": "the answer was not a JSON object with 'edits'"}
    edits = data.get("edits")
    if not isinstance(edits, list) or not all(isinstance(e, dict) for e in edits):
        return {"edits": [], "rationale": data.get("rationale"), "_error": "'edits' must be a list of objects"}
    return {**data, "edits": edits}
