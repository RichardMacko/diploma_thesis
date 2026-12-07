"""Stage: generate and apply a repair (search/replace edits), validate with the generated test.

The model sees the ranked context files of the analysis (full content) and may edit any library
file. Two escape hatches keep a wrong context or a broken test from burning the attempt budget:

* ``need_files``: the defect is in a file that was not shown -> the framework supplies it (sandbox
  library files only) and asks again; at most ``MAX_FILE_REQUESTS`` rounds, not counted as attempts;
* ``test_problem``: the failing test does not demonstrate the bug -> with no edits, the stage stops
  and reports ``test_suspect``; the pipeline may revise the test once (``RunConfig.max_test_revisions``).

Attempts that change nothing (no edits, or edits that leave every file identical) are not executed,
and a repaired run that fails is not re-run: reruns only confirm a pass.
"""
from __future__ import annotations

import json
import re
from typing import Any

from asr.agent.analysis import source_context
from asr.agent.context import AgentContext
from asr.execution.pytest_runner import PytestRun, stability
from asr.llm.parsing import EditError, apply_edits, extract_json

MAX_FILE_REQUESTS = 2
REPAIR_BUDGET = 60_000          # characters of full source shown per prompt

_FORMAT = """Return ONE JSON object in a ```json block:
{{"rationale": "<which invariant is restored and how>",
  "edits": [{{"file": "<library file>", "search": "<exact existing text, unique in the file, including indentation>",
              "replace": "<new text>"}}],
  "need_files": ["<library file you must see before you can repair>"],
  "test_problem": "<empty, or why the failing test does not demonstrate the bug>",
  "skill_feedback": [{{"skill": "<skill name>", "part": "<section or pattern>", "problem": "<what did not fit>",
                       "change": "<what you did instead>"}}]}}
Rules:
- Edit only library code, never tests. Edits may touch any library file; every "search" string must match
  the file exactly once; keep unrelated code unchanged.
- If the defect is in a file that is not shown, return no edits and list the file(s) in "need_files".
- If the test fails for a reason unrelated to the bug (for example an error in its own setup or teardown),
  return no edits and explain it in "test_problem" instead of changing library code to suit a broken test.
- "skill_feedback": only when an instruction, catalogue entry or template in the skills above was wrong, missing or had to be adapted for this bug: name the skill and the part, say what did not fit and what you did instead, in general terms (no file or project names). Otherwise an empty list."""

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

## Source files
{sources}

# Output
""" + _FORMAT + "\n"

RETRY = """Your previous repair did not succeed.

Problem: {problem}

{details}

Previous edits:
```json
{edits}
```

Current content of the source files (your previous edits were reverted):
{sources}

""" + _FORMAT + "\n"

FILES = """The files you asked for:{rejected}

{sources}

""" + _FORMAT + "\n"


def _feedback(reply: dict) -> list[dict]:
    """The model's optional report on skill instructions that did not fit (a claim, checked later)."""
    items = reply.get("skill_feedback") if isinstance(reply, dict) else None
    if not isinstance(items, list):
        return []
    keep = ("skill", "part", "problem", "change")
    return [{k: str(i.get(k) or "").strip() for k in keep} for i in items
            if isinstance(i, dict) and (i.get("problem") or i.get("change"))][:5]


def _norm(path: str) -> str:
    p = path.replace("\\", "/")
    return p[2:] if p.startswith("./") else p


def _is_test_file(path: str) -> bool:
    p = _norm(path)
    name = p.rsplit("/", 1)[-1]
    return bool(re.search(r"(^|/)tests?/", p)) or name.startswith("test_") or name.endswith("_test.py") \
        or name == "conftest.py"


def _is_library_file(path: str) -> bool:
    p = _norm(path)
    return p.endswith(".py") and not _is_test_file(p) and ".." not in p.split("/") and not p.startswith("/")


def _exists(ctx: AgentContext, path: str) -> bool:
    try:
        return ctx.sandbox.exists(path)
    except ValueError:              # path escapes the sandbox
        return False


def _requested(ctx: AgentContext, reply: dict, shown: list[str]) -> tuple[list[str], list[str]]:
    """Requested files split into (provided, refused): only existing library files not shown yet."""
    wanted = reply.get("need_files") or []
    if not isinstance(wanted, list):
        wanted = [wanted]
    ok, bad = [], []
    for f in wanted:
        f = _norm(str(f))
        (ok if _is_library_file(f) and _exists(ctx, f) and f not in shown else bad).append(f)
    return list(dict.fromkeys(ok)), bad


def _run_repaired(ctx: AgentContext, test_path: str, label: str) -> list[PytestRun]:
    runs = [ctx.runner.run(ctx.sandbox.path, [test_path], f"{label}#1")]
    if runs[0].status == "pass":
        runs += [ctx.runner.run(ctx.sandbox.path, [test_path], f"{label}#{i}")
                 for i in range(2, ctx.config.stability_reruns + 1)]
    return runs


def generate_repair(ctx: AgentContext, analysis: dict[str, Any], test: dict[str, Any]) -> dict[str, Any]:
    sel = ctx.select_skills("repair")
    files = [f for f in (analysis.get("context_files") or [analysis.get("main_file")]) if f]
    test_path = test["path"]
    buggy = test["buggy_runs"][0]

    def sources() -> str:
        return source_context(ctx, files, [], full=True, budget=REPAIR_BUDGET)

    prompt = PROMPT.format(skills=sel.prompt(), title=ctx.task.bug_title, report=ctx.task.bug_report,
                           analysis=json.dumps(analysis["model"], indent=2), test_path=test_path, test=test["test"],
                           failure=buggy["output_tail"][-5000:], sources=sources())
    attempts: list[dict[str, Any]] = []
    requests: list[dict[str, Any]] = []
    reply = _reply(ctx.ask("repair", prompt))
    attempt = 0
    test_suspect = None
    while attempt < ctx.config.max_repair_attempts:
        if not reply["edits"] and not reply.get("_error") and reply.get("need_files") \
                and len(requests) < MAX_FILE_REQUESTS:
            ok, bad = _requested(ctx, reply, files)
            requests.append({"requested": reply.get("need_files"), "provided": ok, "refused": bad})
            ctx.log.info(f"repair: model asked for {reply.get('need_files')}; provided {ok or 'nothing'}", "repair")
            files += ok
            rejected = (f"\n(not provided: {', '.join(bad)} - not an existing library file of the repository, "
                        "or already shown)") if bad else ""
            reply = _reply(ctx.ask("repair-files", FILES.format(
                rejected=rejected, sources=source_context(ctx, ok, [], full=True, budget=REPAIR_BUDGET)
                if ok else "(no new file)")))
            continue
        attempt += 1
        ctx.sandbox.restore("base")
        ctx.sandbox.write(test_path, test["test"])
        edits = reply["edits"]
        problem, details = reply.get("_error"), ""
        reported = str(reply.get("test_problem") or "").strip()
        if problem:
            pass
        elif not edits:
            problem = "no edits were proposed" + (f"; the model reports a problem with the test: {reported}"
                                                 if reported else "")
        elif any(_is_test_file(str(e.get("file") or "")) or e.get("file") == test_path for e in edits):
            problem = "edits touch test files; only library code may be changed"
        else:
            # a malformed edit (no "file", a path outside the sandbox) is reported by apply_edits as a
            # failed attempt, never a crash
            before = {e["file"]: ctx.sandbox.read(e["file"]) for e in edits
                      if isinstance(e.get("file"), str) and e["file"] and _exists(ctx, e["file"])}
            try:
                new = apply_edits(before, edits)
            except EditError as exc:
                problem = f"edit could not be applied: {exc}"
            else:
                if all(src == before.get(f) for f, src in new.items()):
                    problem = "the edits change nothing (every search text equals its replacement)"
                for f, src in new.items():
                    if f.endswith(".py"):
                        try:
                            compile(src, f, "exec")
                        except SyntaxError as exc:
                            problem = f"syntax error after edit in {f}: {exc}"
                    ctx.sandbox.write(f, src)
        runs: list[PytestRun] = []
        if not problem:                      # only real code changes are executed
            runs = _run_repaired(ctx, test_path, f"repair-a{attempt}-repaired")
            st = stability(runs)
            if runs[0].status != "pass" or not st["stable"]:
                problem = f"the reproducing test does not pass reliably on the repaired code ({[r.status for r in runs]})"
                details = "Test output (tail):\n```\n" + runs[0].output_tail[-5000:] + "\n```"
        patch = ctx.sandbox.diff("base", exclude=[test_path])
        attempts.append({"attempt": attempt, "rationale": reply.get("rationale"), "edits": edits,
                         "test_problem": reported or None, "executed": bool(runs),
                         "skill_feedback": _feedback(reply),
                         "problem": problem, "patch": patch, "runs": [r.to_dict() for r in runs]})
        ctx.save(f"patches/repair-attempt{attempt}.diff", patch)
        ctx.log.info(f"repair attempt {attempt}: {'OK' if not problem else problem[:160]}", "repair")
        if not problem:
            ctx.save("patches/repair.diff", patch)
            return {"accepted": True, "patch": patch, "rationale": reply.get("rationale"), "attempts": attempts,
                    "file_requests": requests, "context_files": files,
                    "changed_files": [f for f in ctx.sandbox.changed_files("base") if f != test_path]}
        if reported:
            test_suspect = reported
            if not edits:                    # the model declines to repair because the test is wrong
                break
        if attempt == ctx.config.max_repair_attempts:
            break
        ctx.sandbox.restore("base")
        ctx.sandbox.write(test_path, test["test"])
        reply = _reply(ctx.ask("repair-retry", RETRY.format(
            problem=problem, details=details, edits=json.dumps(edits, indent=2), sources=sources())))
    ctx.sandbox.restore("base")
    ctx.sandbox.write(test_path, test["test"])
    return {"accepted": False, "attempts": attempts, "patch": "", "changed_files": [], "file_requests": requests,
            "context_files": files, "test_suspect": test_suspect}


def _reply(text: str) -> dict:
    """The model's repair answer as ``{"edits": [dict, ...], "rationale": ...}``. Unparseable or
    malformed answers become a failed attempt (``_error``) instead of crashing the experiment."""
    try:
        data = extract_json(text)
    except ValueError:
        return {"edits": [], "rationale": None, "_error": "the answer contained no JSON object"}
    if not isinstance(data, dict):
        return {"edits": [], "rationale": None, "_error": "the answer was not a JSON object with 'edits'"}
    edits = data.get("edits", [])
    if not isinstance(edits, list) or not all(isinstance(e, dict) for e in edits):
        return {"edits": [], "rationale": data.get("rationale"), "_error": "'edits' must be a list of objects"}
    return {**data, "edits": edits}
