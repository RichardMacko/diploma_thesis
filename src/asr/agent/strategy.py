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
        out.append({"name": name, "score": score, "reasons": reasons, "summary": s.get("summary", ""),
                    "template": s.get("template", "").strip()})
    out.sort(key=lambda c: (-c["score"], c["name"]))
    return out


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
  "test_plan": "<3-6 sentences: arrange, interrupt, assert>"}}
"""


def choose_strategy(ctx: AgentContext, analysis: dict[str, Any]) -> dict[str, Any]:
    import json
    cands = candidate_strategies(ctx, analysis)
    shortlist = [c for c in cands if c["score"] >= 2] or cands[:3]
    ctx.log.info("rule-based candidates: " + ", ".join(f"{c['name']}({c['score']})" for c in cands), "select")
    sel = ctx.select_skills("strategy")
    text = "\n".join(f"- **{c['name']}** (rule score {c['score']}: {', '.join(c['reasons']) or 'no match'}): "
                     f"{c['summary']}\n  template:\n```python\n{c['template']}\n```" for c in shortlist)
    text = text or "(no catalogue available: describe your own deterministic strategy and give it a short name)"
    prompt = PROMPT.format(skills=sel.prompt(), title=ctx.task.bug_title, report=ctx.task.bug_report,
                           analysis=json.dumps(analysis, indent=2), candidates=text)
    choice = extract_json(ctx.ask("strategy", prompt))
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
    ctx.save("analysis/strategy.json", result)
    ctx.log.info(f"strategy: {choice['strategy']} - {choice.get('rationale', '')[:160]}", "select")
    return result
