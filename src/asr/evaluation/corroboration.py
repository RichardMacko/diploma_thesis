"""Curator side: check the agent-side diagnosis against the hidden evaluation.

The diagnosis (``asr.agent.diagnosis``) only knows what the agent saw, so its causes are
``hypothesis`` at best. The hidden evaluation runs the agent's test on the upstream buggy and fixed
revisions and compares the repair with the reference fix; that is independent evidence. This
module turns it into explicit verdicts:

* ``confirmed`` - an evaluation fact (with its evidence) that establishes a cause;
* ``refuted``   - an evaluation fact that contradicts a diagnosis hypothesis.

Never imported by agent-side code (``tests/test_isolation.py``).
"""
from __future__ import annotations

from typing import Any

# diagnosis codes that say "the test, not the repair, is the problem"
TEST_SUSPECT = {"repair-same-failure", "repair-blames-test", "test-exception-only"}
LOCALISATION = {"localisation-weak-evidence", "localisation-model-disagrees", "localisation-context-incomplete",
                "localisation-none"}


def _fact(code: str, summary: str, evidence: list[str], confirms: set[str] | None = None,
          refutes: set[str] | None = None, stage: str = "test-generation", category: str = "invalid-test") -> dict[str, Any]:
    return {"code": code, "status": "confirmed", "stage": stage, "category": category, "summary": summary,
            "evidence": [e[:400] for e in evidence[:8]], "confirms": sorted(confirms or ()),
            "refutes": sorted(refutes or ())}


def corroborate(diagnosis: dict[str, Any] | None, evaluation: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Evaluation facts that confirm or refute the diagnosis (empty without an evaluation)."""
    if not evaluation:
        return []
    diagnosis = diagnosis or {}
    codes = {f["code"] for f in diagnosis.get("findings", [])}
    outcome = diagnosis.get("outcome") or {}
    facts: list[dict[str, Any]] = []
    if (evaluation.get("hidden_tests_on_buggy") or {}).get("oracle_valid") is False:
        return [_fact("oracle-invalid", "The hidden tests do not fail on the buggy revision; the evaluation cannot "
                      "confirm or refute anything", [], stage="review", category="evaluation")]
    at = evaluation.get("agent_test") or {}
    verdict = at.get("verdict")
    if verdict == "fails-on-fixed":
        ev = [f"{f.get('nodeid')} ({f.get('kind')}): {(f.get('message') or '').strip().splitlines()[0][:200] if (f.get('message') or '').strip() else ''}"
              for f in at.get("fixed_failures") or []]
        facts.append(_fact("test-fails-on-fixed", "The agent's test also fails on the reference fix: it does not "
                           "(only) check the bug, so it cannot validate any repair", ev or [f"on fixed: {at.get('on_fixed')}"],
                           confirms=codes & TEST_SUSPECT))
    elif verdict == "misses-bug":
        facts.append(_fact("test-misses-bug", "The agent's test passes on the upstream buggy revision",
                           [f"on buggy: {at.get('on_buggy')}"], stage="strategy", category="strategy"))
    elif verdict == "detects-bug" and outcome.get("test_reproduces_bug"):
        refuted = codes & TEST_SUSPECT
        if not outcome.get("repair_validated") or refuted:
            facts.append(_fact("test-valid", "The agent's test fails on the buggy and passes on the fixed revision: "
                               "the test is a valid reproduction" + ("; the failure lies in repair/localisation"
                                                                     if not outcome.get("repair_validated") else ""),
                               [f"on buggy: {at.get('on_buggy')}", f"on fixed: {at.get('on_fixed')}"],
                               refutes=refuted, stage="repair", category="repair"))
    hr = evaluation.get("hidden_tests_on_agent_repair") or {}
    if hr and hr.get("passed") is False:
        facts.append(_fact("repair-incomplete", "The validated repair fails the hidden reference tests",
                           [f"{f.get('nodeid')} ({f.get('kind')})" for f in hr.get("failures") or []],
                           stage="repair", category="repair"))
    fix_src = [f for f in evaluation.get("upstream_changed_files") or []
               if f.endswith(".py") and not f.startswith(("tests/", "test/"))]
    context = diagnosis.get("context_files") or []
    if fix_src and context and not outcome.get("repair_validated"):
        missed = [f for f in fix_src if f not in context]
        if missed:
            facts.append(_fact("localisation-missed-fix-file", "The reference fix changes source files that were not in "
                               "the model's source context", [f"not shown: {missed}", f"context: {context}"],
                               confirms=codes & LOCALISATION, stage="analysis", category="localisation"))
        elif codes & LOCALISATION:
            facts.append(_fact("localisation-covered-fix", "Every file the reference fix changes was in the source context",
                               [f"context: {context}"], refutes=codes & LOCALISATION, stage="analysis",
                               category="localisation"))
    return facts
