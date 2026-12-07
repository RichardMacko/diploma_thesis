"""Stage: choose a test strategy (adaptivity level A).

1. Rule-based pre-selection from the strategy catalogue shipped with the
   ``deterministic-interruption-injection`` skill (trigger, timing and framework match).
2. The model chooses among the candidates and must justify the choice and the rejections.
Both steps are recorded.
"""
from __future__ import annotations

from typing import Any

from asr.agent.context import AgentContext
from asr.llm.parsing import extract_json


def candidate_strategies(ctx: AgentContext, analysis: dict[str, Any]) -> list[dict[str, Any]]:
    skill = ctx.skills.get("deterministic-interruption-injection")
    catalogue = skill.data("strategies.toml").get("strategies", {}) if skill else {}
    trigger = analysis.get("trigger")
    timing = analysis.get("timing")
    frameworks = set(ctx.features.get("frameworks", set()))
    out = []
    for name, s in catalogue.items():
        score, reasons = 0, []
        if trigger in s.get("triggers", []):
            score += 2
            reasons.append(f"handles trigger '{trigger}'")
        if timing in s.get("timing", []):
            score += 1
            reasons.append(f"matches timing '{timing}'")
        if frameworks & set(s.get("frameworks", [])):
            score += 1
            reasons.append("framework supported")
        if s.get("determinism") == "high":
            score += 1
            reasons.append("high determinism")
        out.append({"name": name, "score": score, "rule_score": score, "reasons": reasons, "summary": s.get("summary", ""),
                    "template": s.get("template", "").strip()})
    # experience from earlier runs (other tasks) shifts the rule score by at most +/- MAX_PRIOR
    prior = ctx.experience.strategy_prior([c["name"] for c in out], ctx.features, analysis) if ctx.experience else {}
    for c in out:
        p = prior.get(c["name"])
        if p and p["adjustment"]:
            c["score"] = c["rule_score"] + p["adjustment"]
            c["experience"] = p
            c["reasons"] = c["reasons"] + [f"experience {p['adjustment']:+g} ({p['summary']} in earlier runs)"]
    out.sort(key=lambda c: (-c["score"], c["name"]))
    return out


def shortlist_of(cands: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Candidates shown to the model. Experience may reorder them, but the best candidate by the
    rules alone and at least one alternative always stay in (exploration)."""
    short = [c for c in cands if c["score"] >= 2] or cands[:3]
    best_rule = max(cands, key=lambda c: (c["rule_score"], -cands.index(c)), default=None)
    if best_rule is not None and best_rule not in short:
        short.append(best_rule)
    for c in cands:
        if len(short) >= 2:
            break
        if c not in short:
            short.append(c)
    return short


PROMPT = """{skills}

# Task
Choose the test strategy for reproducing this interruption-safety bug with a deterministic test.

## Bug report
### {title}
{report}

## Analysis (previous stage)
```json
{analysis}
```

## Candidate strategies (pre-ranked by the framework's rules)
{candidates}

# Output
Return ONE JSON object in a ```json block:
{{"strategy": "<name>", "rationale": "<why this one>", "rejected": [{{"name": ..., "reason": ...}}],
  "invariants_to_assert": ["<invariant name from the analysis>", ...],
  "test_plan": "<3-6 sentences: arrange, interrupt, assert>",
  "skill_feedback": [{{"skill": "<skill name>", "part": "<section, strategy or template>",
                       "problem": "<what did not fit this bug>", "change": "<what you do instead>"}}]}}
- "skill_feedback": only when an instruction, catalogue entry or template in the skills above was wrong, missing or had to be adapted for this bug: name the skill and the part, say what did not fit and what you did instead, in general terms (no file or project names). Otherwise an empty list.
"""


def choose_strategy(ctx: AgentContext, analysis: dict[str, Any]) -> dict[str, Any]:
    import json
    cands = candidate_strategies(ctx, analysis)
    shortlist = shortlist_of(cands)
    ctx.log.info("rule-based candidates: " + ", ".join(f"{c['name']}({c['score']})" for c in cands), "select")
    sel = ctx.select_skills("strategy")
    text = "\n".join(f"- **{c['name']}** (score {c['score']}: {', '.join(c['reasons']) or 'no match'}): "
                     f"{c['summary']}\n  template:\n```python\n{c['template']}\n```" for c in shortlist)
    influenced = [c for c in cands if c.get("experience")]
    if influenced:
        text += ("\n\nScores marked 'experience' include the outcomes of earlier runs on other bugs with this "
                 "strategy. Treat them as evidence, not as a rule: prefer another strategy when this bug differs.")
        if ctx.experience:
            ctx.experience.record("strategy", [{"strategy": c["name"], "adjustment": c["experience"]["adjustment"],
                                                "summary": c["experience"]["summary"], "runs": c["experience"]["runs"],
                                                "used_for": "strategy ranking"} for c in influenced])
    text = text or "(no catalogue available: describe your own deterministic strategy and give it a short name)"
    prompt = PROMPT.format(skills=sel.prompt(), title=ctx.task.bug_title, report=ctx.task.bug_report,
                           analysis=json.dumps(analysis, indent=2), candidates=text)
    choice = extract_json(ctx.ask("strategy", prompt))
    from asr.agent.repair import _feedback
    choice["skill_feedback"] = _feedback(choice)
    names = {c["name"] for c in cands}
    if not cands:
        # no catalogue (e.g. the injection skill is disabled in an ablation): free-form strategy
        ctx.log.warn("no strategy catalogue available; using the model's free-form strategy", "select")
        choice["free_form"] = True
        template = ""
    else:
        if choice.get("strategy") not in names:
            ctx.log.warn(f"model chose unknown strategy {choice.get('strategy')!r}; falling back to top candidate", "select")
            choice["model_choice_invalid"] = choice.get("strategy")
            choice["strategy"] = shortlist[0]["name"]
        template = next(c for c in cands if c["name"] == choice["strategy"])["template"]
    result = {"candidates": cands, "shortlist": [c["name"] for c in shortlist], "choice": choice,
              "template": template}
    if influenced:
        by_rules = max(cands, key=lambda c: (c["rule_score"], -cands.index(c)))["name"]
        result["experience"] = {"adjusted": {c["name"]: c["experience"]["adjustment"] for c in influenced},
                                "top_by_rules": by_rules, "top_with_experience": cands[0]["name"],
                                "chosen_differs_from_rules": choice.get("strategy") != by_rules}
    ctx.save("analysis/strategy.json", result)
    ctx.log.info(f"strategy: {choice['strategy']} - {choice.get('rationale', '')[:160]}", "select")
    return result
