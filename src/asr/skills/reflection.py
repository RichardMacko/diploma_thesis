"""Reflection after a run: a model reads the whole record of the run and writes lessons from it.

Rule-based records (``asr.skills.evolution``) only catch what a fixed rule anticipates: failures the
diagnosis names, strategy results, remarks on templates. Most of what a run can teach - why an
approach worked, what was assumed early and corrected later, what cost attempts or time for nothing,
where a skill did not fit - is spread over the analysis, the strategy rationale, the test versions,
the mutation loop, the review and the hidden evaluation. The reflection reads all of it.

Safeguards, so that a model-written lesson is never mistaken for an established fact:

* the run is given to the model as **numbered facts** (F1, F2, ...) built deterministically from
  the records; every lesson must cite the facts it rests on, and citations are checked;
* the **framework, not the model, sets the confidence**: ``observed`` only when the lesson cites
  existing facts and the model marks it as shown by them; otherwise ``hypothesis``. A model-written
  lesson is never ``confirmed``;
* the model is told to follow the *later* evidence of a run when it contradicts an earlier belief
  (an assumption in the strategy rationale that the mutation loop or the hidden evaluation refuted);
* the hidden evaluation is given as verdicts and mutant outcomes only - never the reference fix;
* nothing reaches the experience without a human decision in ``asr review``; lessons about the
  tooling (``framework``) are notes for the developer and can never be added to the experience.

This module is curator side: it reads the hidden evaluation of the run.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from asr.llm.parsing import extract_json

REFLECTION_VERSION = 1
KINDS = ("avoid", "try-first", "check", "skill-gap", "efficiency", "framework")
STAGES = ("analysis", "strategy", "test-generation", "repair", "improvement", "review")
MAX_LESSONS = 4

SYSTEM = ("You review the complete record of one automated experiment that tried to reproduce and repair an "
          "interruption-safety bug in an asynchronous Python library. You are careful, concrete and honest "
          "about what the record shows and what it does not.")

PROMPT = """# The run, as numbered facts
Facts marked (evaluation) come from a hidden evaluation that the agent never saw. Facts are in the order
in which the run produced them.

{facts}

# Task
Write the lessons this run teaches an agent that will later work on OTHER interruption-safety bugs, in
other asynchronous Python libraries. Good lessons change what the agent does next time:
- avoid: an approach that failed or misled, and how to recognise the situation;
- try-first: what worked here and for which kind of bug it is likely to work again;
- check: something to verify early that this run checked late or not at all;
- skill-gap: an instruction, template or catalogue entry of a skill that did not fit (name the skill);
- efficiency: attempts, iterations or time spent without effect, and how to avoid them;
- framework: a problem of the tooling, not of the agent's reasoning (a note for the developer).

Rules:
- Every lesson must rest on facts above; cite their ids in "evidence". Do not invent facts.
- "established": true only if the cited facts show it (an execution result, the mutation loop, the
  hidden evaluation). false if it is your interpretation or an untested suspicion.
- If something assumed early in the run (analysis, strategy rationale) was contradicted later (repair,
  mutation loop, review, hidden evaluation), the lesson must follow the later evidence; say so in
  "superseded".
- Generalise: no file, function, class or project names of this repository and nothing about how the
  reference fix looks. Public APIs of anyio, trio, asyncio and pytest may be named.
- Do not restate the outcome ("the test was valid"). A successful run can still teach why it worked,
  what was wasted, or what remained unverified. If the run teaches nothing new, return no lessons.
- At most {max_lessons} lessons, the most useful first.

# Output
Return ONE JSON object in a ```json block:
{{"lessons": [{{"title": "<one line>", "kind": "avoid|try-first|check|skill-gap|efficiency|framework",
   "stage": "analysis|strategy|test-generation|repair|improvement|review", "skill": "<skill name or empty>",
   "lesson": "<2-4 sentences: what to do next time, in general terms>",
   "applies_when": "<the kind of bug or situation>", "evidence": ["F3", "F17"], "established": true,
   "superseded": "<empty, or which earlier belief of the run was corrected later, with fact ids>"}}],
 "nothing_to_learn_because": "<only if lessons is empty>"}}
"""


# -- the run as facts ----------------------------------------------------------------------------------------

def _clip(text: Any, n: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    return s if len(s) <= n else s[: n - 3] + "..."


def run_facts(run: dict[str, Any], ev: dict[str, Any] | None, tests: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """The run's records as a list of numbered, citable facts (deterministic)."""
    facts: list[dict[str, Any]] = []

    def add(stage: str, text: str, source: str = "run") -> None:
        if text:
            facts.append({"id": f"F{len(facts) + 1}", "stage": stage, "source": source, "text": text})

    task, agent = run.get("task") or {}, run.get("agent") or {}
    add("analysis", f"Bug report title: {_clip(task.get('bug_title'), 300)}")
    add("analysis", f"Bug report: {_clip(task.get('bug_report'), 1500)}")
    an = (agent.get("analysis") or {})
    m = an.get("model") or {}
    if m:
        add("analysis", f"Analysis: trigger {m.get('trigger')}, timing {m.get('timing')}, resource "
                        f"{_clip(m.get('resource'), 200)}; summary: {_clip(m.get('summary'), 900)}")
        if m.get("hypotheses"):
            add("analysis", f"Analysis hypotheses (unverified at that point): {_clip(m.get('hypotheses'), 700)}")
    if an.get("context_files"):
        add("analysis", f"Source files shown to the model: {len(an['context_files'])}")
    for stage, sel in (run.get("skill_selection") or {}).items():
        names = ", ".join(f"{s['name']}@{s.get('version', '?')}" for s in sel.get("selected", []))
        exp = sel.get("experience") or []
        add(stage, f"Skills used for {stage}: {names or 'none'}"
                   + (f"; experience entries shown: {', '.join(str(e.get('id')) for e in exp)}" if exp else ""))
    st = agent.get("strategy") or {}
    if st:
        cands = ", ".join(f"{c['name']} {c.get('rule_score', c.get('score'))}"
                          + (f"{c['experience']['adjustment']:+g}" if c.get("experience") else "")
                          for c in st.get("candidates", []))
        add("strategy", f"Strategy candidates (rule score, experience adjustment): {cands}")
        ch = st.get("choice") or {}
        add("strategy", f"Chosen strategy {ch.get('strategy')}; rationale: {_clip(ch.get('rationale'), 1500)}")
        for r in ch.get("rejected") or []:
            add("strategy", f"Rejected strategy {r.get('name')}: {_clip(r.get('reason'), 400)}")
        for f in ch.get("skill_feedback") or []:
            add("strategy", f"Agent's skill feedback ({f.get('skill')}, {f.get('part')}): {_clip(f.get('problem'), 300)} "
                            f"Instead: {_clip(f.get('change'), 300)}")
    tg = agent.get("test_generation") or {}
    for a in tg.get("attempts") or []:
        add("test-generation", f"Test generation attempt {a.get('attempt')}: "
                               f"{'accepted' if a.get('accepted') else 'rejected'} - {_clip(a.get('reason'), 500)}")
    if (tests or {}).get("v0"):
        add("test-generation", "First accepted test (excerpt):\n" + (tests or {})["v0"][:3500])
    tr = agent.get("test_revision")
    if tr:
        add("test-generation", f"Test revision after the repair stage blamed the test: {_clip(tr, 600)}")
    rp = agent.get("repair") or {}
    for a in rp.get("attempts") or []:
        add("repair", f"Repair attempt {a.get('attempt')}: {'executed' if a.get('executed') else 'not executed'}; "
                      f"problem: {_clip(a.get('problem') or 'none', 300)}; test problem reported: "
                      f"{_clip(a.get('test_problem') or 'none', 300)}; rationale: {_clip(a.get('rationale'), 700)}")
        for f in a.get("skill_feedback") or []:
            add("repair", f"Agent's skill feedback ({f.get('skill')}, {f.get('part')}): {_clip(f.get('problem'), 300)} "
                          f"Instead: {_clip(f.get('change'), 300)}")
    if rp.get("file_requests"):
        add("repair", f"Files the repair stage requested: {len(rp['file_requests'])}")
    im = agent.get("improvement") or {}
    for h in im.get("history") or []:
        s = h.get("summary") or {}
        if h.get("event") == "initial":
            surv = [f"{r['id']} {r['operator']}" for r in h.get("results", []) if r.get("status") == "survived"]
            add("improvement", f"Mutation of the repaired code, first test version: killed {s.get('killed')}/"
                               f"{s.get('total', len(h.get('results', [])))}; survivors: {', '.join(surv) or 'none'}")
            continue
        add("improvement", f"Improvement iteration {h.get('iteration')}: {h.get('event')}; newly killed "
                           f"{h.get('newly_killed')}; reasons: {_clip(h.get('reasons'), 300)}")
        for v in h.get("verdicts") or []:
            add("improvement", f"  survivor {v.get('mutant')}: judged {v.get('verdict')}"
                               + (f", strategy {v.get('strategy')}" if v.get("strategy") else "")
                               + f" - {_clip(v.get('reason'), 600)}")
    if im.get("final_summary"):
        add("improvement", f"Final mutation result on the repaired code: {im['final_summary']}")
    if (tests or {}).get("final") and (tests or {}).get("final") != (tests or {}).get("v0"):
        add("improvement", "Final test (excerpt):\n" + (tests or {})["final"][:3500])
    rg = agent.get("regression") or {}
    if rg:
        add("review", f"Regression check: {rg.get('status')}; baseline {_clip(rg.get('baseline'), 120)}; "
                      f"repaired {_clip(rg.get('repaired'), 120)}")
    rv = agent.get("review") or {}
    for u in rv.get("unverified") or []:
        add("review", f"Review - unverified: {_clip(u, 400)}")
    for p in rv.get("sibling_paths") or []:
        add("review", f"Review - sibling path: {_clip(p, 400)}")
    d = run.get("diagnosis") or {}
    for f in d.get("findings") or []:
        add("review", f"Diagnosis finding {f.get('code')} ({f.get('status')}, {f.get('severity')}): {_clip(f.get('summary'), 300)}")
    eff = d.get("efficiency") or {}
    if eff:
        groups = ", ".join(f"{k} {v.get('runs')}x/{v.get('seconds')}s" for k, v in (eff.get("by_group") or {}).items())
        add("review", f"Effort: {eff.get('executions')} test executions in {eff.get('seconds')}s ({groups}); "
                      f"model calls {(run.get('llm') or {}).get('calls')}; total run time {run.get('seconds')}s")
    o = run.get("outcome") or {}
    add("review", f"Agent-side outcome: test reproduces bug {o.get('test_reproduces_bug')}, repair validated "
                  f"{o.get('repair_validated')}, mutation score {o.get('mutation_score')}; stop reason: "
                  f"{_clip(run.get('stop_reason') or 'none', 200)}")
    if ev:
        s = ev.get("summary") or {}
        add("review", f"Hidden evaluation: agent test on upstream buggy/fixed: {s.get('agent_test_verdict')}; "
                      f"hidden reference tests pass on the agent's repair: {s.get('hidden_tests_pass_on_agent_repair')}; "
                      f"agent changed the same functions as the reference fix: {s.get('same_functions')}; "
                      f"reference tests fail on the buggy and pass on the fixed version: {s.get('oracle_valid')}", "evaluation")
        um = ev.get("upstream_mutation") or {}
        hidden = {r["id"]: r.get("status") for r in (um.get("hidden_tests") or {}).get("results", [])}
        rows = [f"{r['id']} {r['operator']}: agent test {r.get('status')}, reference tests {hidden.get(r['id'], 'n/a')}"
                for r in (um.get("agent_test") or {}).get("results", [])]
        if rows:
            add("review", "Mutants of the reference fix: " + "; ".join(rows), "evaluation")
    return facts


def render_facts(facts: list[dict[str, Any]]) -> str:
    return "\n".join(f"[{f['id']}] ({f['stage']}{', evaluation' if f['source'] == 'evaluation' else ''}) {f['text']}"
                     for f in facts)


def read_tests(run_dir: Path) -> dict[str, str]:
    out = {}
    for key, name in (("v0", "generated-v0.py"), ("final", "final_test.py")):
        p = run_dir / "tests" / name
        if p.exists():
            out[key] = p.read_text(encoding="utf-8", errors="replace")
    return out


# -- the reflection ------------------------------------------------------------------------------------------

def held_up(stage: str, ev: dict[str, Any] | None) -> bool:
    """Did what this stage built hold up in the hidden evaluation?"""
    s = (ev or {}).get("summary") or {}
    if stage == "repair":
        return s.get("hidden_tests_pass_on_agent_repair") is True
    if stage == "review":
        return s.get("agent_test_verdict") == "detects-bug" and s.get("hidden_tests_pass_on_agent_repair") is True
    return s.get("agent_test_verdict") == "detects-bug"


def grade(lesson: dict[str, Any], ev: dict[str, Any] | None) -> tuple[str, str]:
    """(confidence, why). The framework decides; a model-written lesson is never ``confirmed``."""
    if not lesson["evidence"]:
        return "hypothesis", "cites no existing fact of the run"
    if not lesson["established"]:
        return "hypothesis", "the model marks it as its interpretation"
    if lesson["kind"] == "try-first" and not held_up(lesson["stage"], ev):
        return "hypothesis", ("recommends an approach that the hidden evaluation did not confirm" if ev
                              else "recommends an approach; no hidden evaluation to confirm it")
    return "observed", "cites facts of the run that show it"


def validate(reply: dict[str, Any], facts: list[dict[str, Any]], ev: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Keep well-formed lessons; check citations; set the confidence from the evidence, not from the model."""
    if not isinstance(reply, dict):
        return []
    by_id = {f["id"]: f for f in facts}
    out = []
    for raw in (reply.get("lessons") or [])[:MAX_LESSONS]:
        if not isinstance(raw, dict) or not str(raw.get("lesson") or "").strip():
            continue
        cited = [str(x).strip() for x in raw.get("evidence") or [] if str(x).strip() in by_id]
        bogus = [str(x) for x in raw.get("evidence") or [] if str(x).strip() not in by_id]
        kind = raw.get("kind") if raw.get("kind") in KINDS else "check"
        stage = raw.get("stage") if raw.get("stage") in STAGES else "test-generation"
        established = raw.get("established") is True
        lesson = {
            "title": _clip(raw.get("title") or raw.get("lesson"), 140), "kind": kind, "stage": stage,
            "skill": str(raw.get("skill") or "").strip(), "lesson": str(raw["lesson"]).strip(),
            "applies_when": _clip(raw.get("applies_when"), 300), "evidence": cited, "unknown_evidence": bogus,
            "established": established, "superseded": _clip(raw.get("superseded"), 500),
            "uses_evaluation": any(by_id[c]["source"] == "evaluation" for c in cited),
            "evidence_text": [f"[{c}] {_clip(by_id[c]['text'], 300)}" for c in cited],
        }
        lesson["confidence"], lesson["graded"] = grade(lesson, ev)
        out.append(lesson)
    return out


def reflect(run: dict[str, Any], ev: dict[str, Any] | None, complete, tests: dict[str, str] | None = None) -> dict[str, Any]:
    """Run the reflection. ``complete(system, prompt, purpose) -> text`` is the model call."""
    facts = run_facts(run, ev, tests)
    prompt = PROMPT.format(facts=render_facts(facts), max_lessons=MAX_LESSONS)
    text = complete(SYSTEM, prompt, "reflection")
    if not isinstance(text, str):
        text = getattr(text, "text", "") or ""
    try:
        reply = extract_json(text)
    except ValueError:
        reply = None
    if not isinstance(reply, dict):
        raise ValueError("the reflection reply contains no JSON object")
    lessons = validate(reply, facts, ev)
    return {"version": REFLECTION_VERSION, "facts": len(facts), "lessons": lessons,
            "nothing_to_learn_because": _clip(reply.get("nothing_to_learn_because"), 400) if not lessons else "",
            "fact_list": facts}


def summary(result: dict[str, Any]) -> dict[str, Any]:
    """What run.json keeps (the facts stay in reflection.json)."""
    return {k: v for k, v in result.items() if k != "fact_list"}


def why_not(run: dict[str, Any]) -> str | None:
    """None if the run may be reflected on (the same gate as for recording lessons)."""
    from asr.skills.review import why_not_recorded
    return why_not_recorded(run)


def reflect_run(run_id: str, provider_name: str = "claude-code", model: str | None = "sonnet",
                force: bool = False, provider=None) -> dict[str, Any]:
    """``asr reflect``: reflect on a finished run after the fact, then re-record its lessons."""
    from asr.llm.base import Transcript, make_provider
    from asr.records import find_run_dir, render_report
    from asr.skills.review import learn_from_run
    from asr.util import now_iso, read_json, write_json, write_text
    run_dir = find_run_dir(run_id)
    if not run_dir:
        raise FileNotFoundError(run_id)
    run = read_json(run_dir / "run.json") or {}
    ev = read_json(run_dir / "evaluation.json")
    reason = why_not(run)
    if reason:
        raise PermissionError(f"no reflection on this run: {reason}")
    if (run_dir / "reflection.json").exists() and not force:
        raise FileExistsError(f"{run_id} already has a reflection (use --force to replace it)")
    llm = Transcript(provider or make_provider(provider_name, model), run_dir / "reflection-llm")
    result = reflect(run, ev, llm.complete, read_tests(run_dir))
    result.update({"created": now_iso(), "when": "after the run (asr reflect)", "llm": llm.totals()})
    write_json(run_dir / "reflection.json", result)
    run["reflection"] = summary(result)
    write_json(run_dir / "run.json", run)
    learning = learn_from_run(run)
    if learning:
        run["learning"] = learning
        write_json(run_dir / "run.json", run)
    write_text(run_dir / "report.md", render_report(run, ev))
    return run["reflection"] | {"learning": learning}
