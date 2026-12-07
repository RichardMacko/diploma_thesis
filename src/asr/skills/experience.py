"""Curator side: facts about a finished run that the learning cycle records (``asr.skills.evolution``)
and offers for review (``asr.skills.review``).

* ``run_features``: coarse bug features (framework, trigger, timing, resource) used to group records
  and to judge how similar a later bug is;
* ``strategy_outcome``: what the strategy a run used achieved - from the hidden evaluation where there
  is one (``confirmed``), otherwise from the agent's own result (``observed``);
* ``skill_feedback_of``: where the agent had to correct or work around a skill - its own structured
  report (``skill_feedback``), or, for runs from before that field existed, the sentences of the
  strategy rationale that talk about adapting the template.

Experience itself is no longer built here: it is one file, ``knowledge/experience.md``, that only
receives entries a person approved in ``asr review``.
"""
from __future__ import annotations

import re
from typing import Any

# lessons written before codes existed: recognised by the titles the old triggers produced
LEGACY_TITLES = (("Survivor-driven refinement killed", "refinement-accepted"),
                 ("Proposed test refinement was rejected", "refinement-rejected"),
                 ("Generated test misses", "mutant-survived"),
                 ("Repair passed the agent's own test but failed", "repair-incomplete"),
                 ("Generated test was rejected because of an error in the test itself", "test-self-error"))

RESULT_TEXT = {
    "valid-reproduction": "produced a test that the hidden evaluation confirmed as valid",
    "invalid-test": "produced a test that also failed on the reference fix (invalid test)",
    "missed-bug": "produced a test that passed on the buggy code (missed the bug)",
    "reproduced-unverified": "produced a test that failed on the buggy code (no oracle to verify it)",
    "not-triggered": "did not trigger the bug in any attempt",
}


def lesson_code(meta: dict[str, Any], body: str) -> str:
    if meta.get("code"):
        return str(meta["code"])
    title = next((l[2:].strip() for l in body.splitlines() if l.startswith("# ")), "")
    return next((code for prefix, code in LEGACY_TITLES if title.startswith(prefix)), f"legacy:{meta.get('id')}")


def run_features(run: dict[str, Any]) -> dict[str, Any]:
    an = (run.get("agent") or {}).get("analysis") or {}
    feats = (an.get("static") or {}).get("features") or {}
    model = an.get("model") or {}
    return {"frameworks": sorted(feats.get("frameworks") or []), "trigger": model.get("trigger") or "",
            "timing": model.get("timing") or "", "resources": sorted(feats.get("resources") or [])}


def strategy_outcome(run: dict[str, Any], ev: dict[str, Any] | None) -> tuple[str, str] | None:
    """(result category, confidence) of the strategy a run used, or None if not informative."""
    verdict = ((ev or {}).get("agent_test") or {}).get("verdict")
    if (ev or {}).get("hidden_tests_on_buggy", {}).get("oracle_valid") is False:
        verdict = None                        # an invalid oracle confirms nothing
    if verdict == "detects-bug":
        return "valid-reproduction", "confirmed"
    if verdict == "fails-on-fixed":
        return "invalid-test", "confirmed"
    if verdict == "misses-bug":
        return "missed-bug", "confirmed"
    o = run.get("outcome") or {}
    if o.get("test_reproduces_bug"):
        return "reproduced-unverified", "observed"
    codes = {f.get("code") for f in (run.get("diagnosis") or {}).get("findings", [])}
    attempts = ((run.get("agent") or {}).get("test_generation") or {}).get("attempts") or []
    if "bug-not-triggered" in codes or (attempts and all("PASSED on the buggy code" in (a.get("reason") or "")
                                                         for a in attempts)):
        return "not-triggered", "observed"
    return None


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z`\"'(])", text or "") if s.strip()]


def skill_feedback_of(run: dict[str, Any]) -> list[dict[str, Any]]:
    """Places where the agent corrected or worked around a skill in this run (claims, not facts)."""
    agent = run.get("agent") or {}
    choice = (agent.get("strategy") or {}).get("choice") or {}
    strategy = choice.get("strategy") or ""
    out = []
    reported = [dict(f, stage="strategy", origin="reported") for f in choice.get("skill_feedback") or []]
    if not reported and strategy and "skill_feedback" not in choice:
        # runs from before the structured field: the rationale's remarks on adapting the template
        said = [s for s in _sentences(choice.get("rationale") or "") if re.search(r"\btemplate", s, re.I)]
        if said:
            reported = [{"skill": "", "part": f"template of strategy `{strategy}`", "problem": " ".join(said),
                         "change": "", "stage": "strategy", "origin": "rationale"}]
    out += reported
    for a in (agent.get("repair") or {}).get("attempts") or []:
        out += [dict(f, stage="repair", origin="reported") for f in a.get("skill_feedback") or []]
    for f in out:
        f["strategy"] = strategy
    return out
