"""Stage: regression validation against a baseline + model review of the patch."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from asr.agent.context import AgentContext
from asr.llm.parsing import extract_json


def regression_selection(ctx: AgentContext, changed_files: list[str]) -> list[str]:
    if ctx.task.tests.regression:
        return [t for t in ctx.task.tests.regression if ctx.sandbox.exists(t)]
    out = []
    for f in changed_files:
        stem = Path(f).stem.lstrip("_")
        for cand in (f"tests/test_{stem}.py", f"test/test_{stem}.py"):
            if ctx.sandbox.exists(cand):
                out.append(cand)
    return out


def run_regression(ctx: AgentContext, changed_files: list[str]) -> dict[str, Any]:
    sel = regression_selection(ctx, changed_files)
    if not sel:
        ctx.log.warn("no related existing tests found for regression validation", "regression")
        return {"selection": [], "status": "skipped"}
    base = ctx.runner.run(ctx.baseline.path, sel, "regression-baseline")
    rep = ctx.runner.run(ctx.sandbox.path, sel, "regression-repaired")
    bm, rm = base.outcome_map(), rep.outcome_map()
    regressions = sorted(t for t, o in rm.items() if o in ("failed", "error") and bm.get(t) == "passed")
    fixed = sorted(t for t, o in rm.items() if o == "passed" and bm.get(t) in ("failed", "error"))
    preexisting = sorted(t for t, o in rm.items() if o in ("failed", "error") and bm.get(t) in ("failed", "error"))
    confirmed = []
    if regressions:  # confirm: rerun both sides to rule out flakiness
        b2 = ctx.runner.run(ctx.baseline.path, regressions, "regression-confirm-baseline").outcome_map()
        r2 = ctx.runner.run(ctx.sandbox.path, regressions, "regression-confirm-repaired").outcome_map()
        confirmed = [t for t in regressions if b2.get(t) == "passed" and r2.get(t) in ("failed", "error")]
    status = "regressions" if confirmed else ("flaky-differences" if regressions else "clean")
    result = {"selection": sel, "status": status, "baseline": base.brief(), "repaired": rep.brief(),
              "baseline_counts": base.counts, "repaired_counts": rep.counts,
              "regressions": regressions, "confirmed_regressions": confirmed,
              "newly_passing": fixed, "preexisting_failures": preexisting}
    ctx.log.info(f"regression: {status}; baseline {base.brief()}; repaired {rep.brief()}", "regression")
    return result


REVIEW_PROMPT = """{skills}

# Task
Review this repair of an interruption-safety bug.

## Bug report
### {title}
{report}

## Patch
```diff
{patch}
```

## Final generated test
```python
{test}
```

## Validation evidence (real executions)
- generated test on buggy code: {buggy}
- generated test on repaired code: {repaired}
- mutation testing on the repaired code: {mutation}
- regression tests ({selection}): {regression}

# Output
ONE ```json block: {{"restored_invariants": [...], "mechanism": "<the line(s) that restore them>",
"non_interrupted_path_risk": "<could normal behaviour change?>", "sibling_paths": ["<other code paths with the same risk>"],
"unverified": ["<what the evidence does not show>"], "confidence": "low|medium|high"}}
"""


def review(ctx: AgentContext, repair, improvement, regression, buggy_summary, repaired_summary) -> dict[str, Any]:
    sel = ctx.select_skills("review")
    prompt = REVIEW_PROMPT.format(
        skills=sel.prompt(), title=ctx.task.bug_title, report=ctx.task.bug_report, patch=repair["patch"],
        test=improvement["final_test"] if improvement else "", buggy=buggy_summary, repaired=repaired_summary,
        mutation=json.dumps(improvement["final_summary"]) if improvement else "not run",
        selection=", ".join(regression.get("selection", [])) or "none",
        regression=json.dumps({k: regression.get(k) for k in ("status", "baseline", "repaired", "confirmed_regressions")}))
    try:
        out = extract_json(ctx.ask("review", prompt))
    except ValueError as exc:
        out = {"error": str(exc)}
    ctx.save("analysis/review.json", out)
    return out
