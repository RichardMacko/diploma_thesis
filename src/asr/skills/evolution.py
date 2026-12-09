"""Skill evolution between experiments (adaptivity level C).

    run + evaluation --extract--> lessons --propose--> proposal (new SKILL.md + diff)
                     --apply (human decision)--> new skill version + CHANGELOG + history snapshot

Lessons and proposals are Markdown files with frontmatter under ``knowledge/``; every
artifact links back to the experiment(s) that produced the evidence. Lessons are only
extracted from tasks in the ``development`` split, so held-out tasks stay unseen.
"""
from __future__ import annotations

import difflib
import json
import re
import shutil
from pathlib import Path
from typing import Any

from asr.paths import layout
from asr.records import find_run_dir
from asr.skills.frontmatter import split_frontmatter
from asr.skills.registry import load_skill
from asr.util import now_iso, read_json, write_text


def _fm(meta: dict[str, Any]) -> str:
    lines = ["---"]
    for k, v in meta.items():
        if isinstance(v, list):
            lines.append(f"{k}: [{', '.join(str(x) for x in v)}]")
        else:
            lines.append(f"{k}: {v}")
    return "\n".join(lines + ["---", ""])


def lessons_dir() -> Path:
    d = layout().knowledge / "lessons"
    d.mkdir(parents=True, exist_ok=True)
    return d


def proposals_dir() -> Path:
    d = layout().knowledge / "proposals"
    d.mkdir(parents=True, exist_ok=True)
    return d


# -- lessons --------------------------------------------------------------------------------------------------
#
# A lesson is a candidate skill change backed by evidence from one run. Its ``confidence`` says how
# much the evidence establishes:
#   confirmed  - established by independent execution evidence (the hidden evaluation of this run);
#   observed   - a fact in the run's records whose cause is not established;
#   hypothesis - an inferred cause or a model's claim; needs confirmation before it changes a skill;
#   refuted    - a hypothesis the hidden evaluation contradicts (kept as a record, status "refuted").
# Lessons never change a skill by themselves: ``propose`` drafts a revision (refusing hypotheses
# unless explicitly allowed) and only ``apply_proposal`` - a human decision - changes the skill.

CONFIDENCE_NOTE = {
    "confirmed": "Established by independent evidence (hidden evaluation of this run).",
    "observed": "A fact in the run's own records; the cause is not established by it.",
    "hypothesis": "An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding "
                  "in further runs) before it changes a skill; `asr skills propose` refuses it unless "
                  "--allow-hypotheses is given.",
    "refuted": "A hypothesis contradicted by the hidden evaluation; kept as a record, not as a lesson to apply.",
}

# Bump when the rules below change: ``asr review`` then re-records every earlier run with the new rules,
# so a correction reaches old runs without anyone remembering to re-extract them.
LESSON_RULES_VERSION = 2

# pipeline stage -> skill that is responsible when the run did not record a selection
STAGE_SKILL = {"analysis": "interruption-safety-analysis", "prepare": "async-resource-lifecycle-analysis",
               "strategy": "deterministic-interruption-injection", "test-generation": "invariant-test-generation",
               "repair": "interruption-safety-repair-patterns", "improvement": "test-evaluation-mutation",
               "review": "regression-validation-review"}

# finding code -> (lesson kind, title, candidate generalisation). Generalisations are deliberately
# project-independent; task facts stay in the evidence section.
LESSON_RULES: dict[str, tuple[str, str, str]] = {
    "test-invalid-failure": ("failure", "Generated test failed for a reason other than the invariant",
                             "A test must fail only through an explicit invariant assertion (with a message naming the "
                             "invariant) or an exception the bug report predicts. Setup and teardown must not be able "
                             "to fail: release servers, listeners and task groups only after the code under test has "
                             "finished, and never assert a precondition as if it were the invariant."),
    "test-self-error": ("failure", "Generated test was broken in itself",
                        "Use only the public API and fixtures that exist in the repository; check imports and "
                        "fixture names against the conventions shown."),
    "test-passes-on-buggy": ("failure", "Generated test did not hit the faulty interruption window",
                             "Interrupt deterministically at the await point the analysis names, and check inside the "
                             "test that the interruption really happened in that window before asserting."),
    "bug-not-triggered": ("failure", "No generated test triggered the bug",
                          "When every attempt passes on the buggy code, change the interruption technique rather "
                          "than the assertions."),
    "test-flaky": ("failure", "Generated test was flaky on the buggy code",
                   "Synchronise with events or checkpoints, never with sleeps or timing."),
    "test-exception-only": ("failure", "Accepted test relied on an escaping exception instead of an assertion",
                            "Catch the expected exception with pytest.raises and assert the invariant explicitly; an "
                            "escaping exception can also come from the test's own code."),
    "test-fails-on-fixed": ("failure", "The agent's test also fails on the reference fix",
                            "A test that fails on a correct fix is worse than no test. Before accepting a failing "
                            "test, attribute its failure to the invariant (failing line, exception type), not to the "
                            "test's own setup or teardown."),
    "test-misses-bug": ("failure", "The agent's test passes on the upstream buggy revision",
                        "Verify that the interruption reaches the faulty window on the real buggy code."),
    "repair-same-failure": ("failure", "Repaired code failed the test exactly like the buggy code",
                            "When a repair does not change how the test fails (same test line and exception types), "
                            "suspect the test before repairing again."),
    "repair-blames-test": ("failure", "The repair model reported that the test does not demonstrate the bug",
                           "Let the test stage check the reported problem (failure origin) before more repair attempts."),
    "repair-no-edits": ("failure", "Repair attempts proposed no edit",
                        "When the shown code does not contain the defect, request the missing file; when the test "
                        "is at fault, report it as a test problem instead of returning an empty repair."),
    "repair-edit-mismatch": ("failure", "Repair edits did not match the source text",
                             "Copy search text verbatim from the shown source, including indentation, and keep each "
                             "search block small and unique."),
    "repair-syntax-error": ("failure", "Repair produced code that does not compile",
                            "Edit whole statements; keep try/finally blocks balanced."),
    "repair-incomplete": ("failure", "Repair passed the agent's own test but failed the reference tests",
                          "The agent-side test did not encode every invariant the reference tests check; repair "
                          "patterns should name the invariant the repair missed."),
    "localisation-missed-fix-file": ("failure", "The faulty file was not in the model's source context",
                                     "Localise from the API named in the bug title first, and include the files "
                                     "that define the functions the report's reproduction calls."),
    "localisation-model-disagrees": ("failure", "The model suspected code outside the source context",
                                     "When the analysis suspects another file, bring it into the context before "
                                     "test generation and repair."),
    "localisation-context-incomplete": ("failure", "Repair needed files the analysis had not provided",
                                        "Include the callers and callees of the suspected functions in the context."),
    "localisation-weak-evidence": ("failure", "Primary file chosen without title evidence",
                                   "Prefer files that define the API the bug title names."),
    "localisation-none": ("failure", "No source file located", "Require source hints or a named API for every task."),
    "regression-failures": ("failure", "Repair caused regressions in the existing tests",
                            "Review the repair against the callers of the changed functions."),
}


def _skill_for(stage: str, run: dict[str, Any]) -> str:
    """The skill responsible for a stage: the default one if it was used, else the first selected."""
    selected = [s.get("name") for s in ((run.get("skill_selection") or {}).get(stage) or {}).get("selected", [])]
    default = STAGE_SKILL.get(stage, "invariant-test-generation")
    return default if not selected or default in selected else selected[0]


def _existing_lessons() -> list[tuple[dict[str, Any], Path]]:
    out = []
    for p in sorted(lessons_dir().glob("*.md")):
        try:
            meta, _ = split_frontmatter(p.read_text(encoding="utf-8"))
        except OSError:
            continue
        out.append((meta, p))
    return out


def _repository_lessons(run: dict[str, Any]) -> list[dict[str, Any]]:
    """Lessons the model wrote in a whole-repository run (``asr run <project>``). No hidden evaluation
    exists there, so the framework cannot grade them: every one is a hypothesis for the human."""
    out = []
    for rl in run.get("lessons") or []:
        stage = str(rl.get("stage") or "exploration")
        slug = re.sub(r"[^a-z0-9]+", "-", str(rl.get("title", "")).lower()).strip("-")[:40] or "lesson"
        out.append({"code": f"repository:{stage}:{slug}", "skill": "repository-interruption-test-suite",
                    "stage": stage, "kind": f"repository-{rl.get('kind') or 'check'}", "confidence": "hypothesis",
                    "title": str(rl.get("title") or slug), "summary": "",
                    "evidence": [str(e) for e in rl.get("evidence") or []], "generalisation": str(rl.get("lesson") or ""),
                    "source": "repository-run",
                    "facts": {"stages": stage, "project": (run.get("task") or {}).get("project", "")}})
    # proposed test patterns for the battery (new, or an improvement of an existing pattern)
    from asr.skills.battery import patterns
    known = {p["id"]: p for p in patterns()}
    for bp in run.get("battery_proposals") or []:
        if not str(bp.get("text") or "").strip():
            continue
        target = known.get(str(bp.get("pattern") or "").strip())
        slug = re.sub(r"[^a-z0-9]+", "-", str(bp.get("title", "")).lower()).strip("-")[:40] or "pattern"
        key = target["key"] if target and target["key"] else f"battery:{slug}"
        out.append({"code": key, "skill": "repository-interruption-test-suite", "stage": "exploration",
                    "kind": "battery-pattern", "confidence": "hypothesis",
                    "title": str(bp.get("title") or (target or {}).get("title") or slug),
                    "summary": f"Improves battery pattern {target['id']}." if target else "New battery pattern.",
                    "evidence": [str(bp.get("why") or "(no evidence given)")], "generalisation": str(bp["text"]),
                    "source": "repository-run", "facts": {"stages": "exploration", "battery": target["id"] if target else "new"}})
    return out


def candidate_lessons(run: dict[str, Any], ev: dict[str, Any]) -> list[dict[str, Any]]:
    """All lesson candidates of one run (pure function of the run record and its evaluation)."""
    if run.get("kind") == "repository":
        return _repository_lessons(run)
    from asr.agent.diagnosis import diagnose            # agent-side, deterministic, no oracle
    from asr.evaluation.corroboration import corroborate
    agent = run.get("agent", {})
    diagnosis = run.get("diagnosis") or diagnose(run)
    facts = ev.get("corroboration") if "corroboration" in ev else corroborate(diagnosis, ev)
    confirmed_by = {c: f for f in facts for c in f.get("confirms", [])}
    refuted_by = {c: f for f in facts for c in f.get("refutes", [])}
    found: list[dict[str, Any]] = []

    def add(code: str, stage: str, confidence: str, evidence: list[str], summary: str = "", kind: str | None = None,
            title: str | None = None, generalisation: str | None = None, source: str = "diagnosis",
            skill: str | None = None, facts: dict[str, Any] | None = None) -> None:
        rk, rt, rg = LESSON_RULES.get(code, ("failure", summary or code, ""))
        found.append({"code": code, "skill": skill or _skill_for(stage, run), "stage": stage, "kind": kind or rk,
                      "confidence": confidence, "title": title or rt, "summary": summary,
                      "evidence": [e for e in evidence if e], "generalisation": generalisation or rg, "source": source,
                      "facts": facts or {}})

    # 1. diagnosis findings (agent side), graded by the hidden evaluation where it has something to say
    for f in diagnosis.get("findings", []):
        if f["code"] not in LESSON_RULES or f["severity"] == "info":
            continue
        confidence = "hypothesis" if f["status"] == "hypothesis" else "observed"
        evidence = list(f.get("evidence") or [])
        if f["code"] in confirmed_by:
            c = confirmed_by[f["code"]]
            confidence = "confirmed"
            evidence += [f"hidden evaluation ({c['code']}): {c['summary']}"] + c.get("evidence", [])
        elif f["code"] in refuted_by:
            c = refuted_by[f["code"]]
            confidence = "refuted"
            evidence += [f"hidden evaluation ({c['code']}): {c['summary']}"] + c.get("evidence", [])
        if f.get("model_claim"):
            evidence = [f"(model claim) {e}" if e.startswith("model:") else e for e in evidence]
        add(f["code"], f["stage"], confidence, evidence, f["summary"])
    # 2. evaluation facts that are lessons in their own right
    for c in facts:
        if c["code"] in LESSON_RULES and not any(l["code"] == c["code"] for l in found):
            add(c["code"], c["stage"], "confirmed", c.get("evidence", []), c["summary"], source="evaluation")
    # 3. the agent test missed mutants of the upstream fix (execution evidence). Only a mutant that the
    #    reference tests kill establishes a test weakness; one the reference tests miss as well may be out of
    #    the bug's scope or equivalent, so that lesson is a hypothesis to check, not a confirmed finding.
    um = ev.get("upstream_mutation") or {}
    if (ev.get("agent_test") or {}).get("verdict") != "fails-on-fixed":
        h_res = {r["id"]: r for r in (um.get("hidden_tests") or {}).get("results", [])}
        for r in (um.get("agent_test") or {}).get("results", []):
            if r["status"] == "survived":
                ref = h_res.get(r["id"], {}).get("status")
                evidence = [f"{r['id']} {r['operator']} in {r['function']}: {r.get('description', '')}",
                            f"reference tests: {ref or 'n/a'}"]
                if ref == "killed":
                    add(f"mutant-survived:{r['operator']}", "test-generation", "confirmed", evidence,
                        title=f"Generated test misses `{r['operator']}` mutant (reference test kills it)",
                        generalisation=f"Tests should assert the property probed by `{r['operator']}`.",
                        source="evaluation")
                else:
                    add(f"mutant-survived:{r['operator']}", "test-generation", "hypothesis", evidence,
                        title=f"Generated test misses `{r['operator']}` mutant (reference tests miss it too)",
                        generalisation=f"A surviving `{r['operator']}` mutant may concern behaviour outside the "
                                       "reported bug. Check whether the property it probes belongs to the bug "
                                       "before adding an assertion for it.", source="evaluation")
    # 4. improvement loop: accepted refinements are positive evidence for the survivor->strategy map
    for h in (agent.get("improvement") or {}).get("history", []):
        if h.get("event") == "accepted":
            strategies = sorted({v.get("strategy") for v in h.get("verdicts", []) if v.get("strategy")})
            add("refinement-accepted", "improvement", "observed",
                [f"strategies {strategies}"] + [f"{v.get('mutant')} ({v.get('verdict')}): {v.get('reason', '')}"
                                                for v in h.get("verdicts", [])],
                kind="success", title=f"Survivor-driven refinement killed {h.get('newly_killed')}",
                generalisation="Keep this operator->strategy mapping.", source="improvement")
        elif h.get("event") == "rejected":
            add("refinement-rejected", "improvement", "observed", ["; ".join(h.get("reasons", []))],
                title="Proposed test refinement was rejected",
                generalisation="Refinements must keep bug detection and existing kills.", source="improvement")
    # 5. what the chosen strategy achieved on this kind of bug (asr review groups these by bug kind)
    from asr.skills.experience import RESULT_TEXT, run_features, skill_feedback_of, strategy_outcome
    feats = run_features(run)
    verdict = (ev.get("agent_test") or {}).get("verdict")
    choice = (agent.get("strategy") or {}).get("choice") or {}
    name = choice.get("strategy")
    outcome = strategy_outcome(run, ev) if name and not choice.get("free_form") else None
    if outcome:
        result, conf = outcome
        kind_of_bug = " ".join(x for x in (feats["trigger"], "bug") if x) + (f" ({feats['timing']})" if feats["timing"] else "")
        add(f"strategy-outcome:{name}:{result}", "strategy", conf,
            [f"hidden evaluation of the agent's test: {verdict}" if verdict else
             f"agent side: test reproduces the bug = {(run.get('outcome') or {}).get('test_reproduces_bug')}",
             f"bug: trigger {feats['trigger'] or '?'}, timing {feats['timing'] or '?'}, "
             f"frameworks {', '.join(feats['frameworks']) or '?'}"],
            kind="strategy", title=f"Strategy `{name}` {RESULT_TEXT[result]}",
            generalisation=f"For a {kind_of_bug}, strategy `{name}` {RESULT_TEXT[result]}.",
            source="evaluation" if conf == "confirmed" else "run", skill=_skill_for("strategy", run),
            facts={"strategy": name, "result": result, "trigger": feats["trigger"], "timing": feats["timing"],
                   "frameworks": feats["frameworks"]})
    # 6. where the agent corrected or worked around a skill: its claim, graded by whether what it built
    #    this way held up in the hidden evaluation
    repaired_ok = (ev.get("summary") or {}).get("hidden_tests_pass_on_agent_repair")
    for fb in skill_feedback_of(run):
        part = fb.get("part") or "an instruction"
        if fb["stage"] == "strategy" and (fb.get("origin") == "rationale" or "template" in part.lower()) and name:
            code, part = f"skill-feedback:template:{name}", f"template of strategy `{name}`"
        else:
            code = "skill-feedback:" + (re.sub(r"[^a-z0-9]+", "-", part.lower()).strip("-")[:48] or "general")
        held = verdict == "detects-bug" if fb["stage"] == "strategy" else repaired_ok is True
        evidence = [f"agent ({fb['stage']} stage, {'its own report' if fb.get('origin') == 'reported' else 'strategy rationale'}): "
                    + " ".join(x for x in (fb.get("problem"), fb.get("change") and f"Instead: {fb['change']}") if x)]
        evidence.append("hidden evaluation: what the agent built this way is valid" if held else
                        "not confirmed by the hidden evaluation" if ev else "no hidden evaluation (no oracle)")
        text = fb.get("change") or fb.get("problem") or ""
        if fb.get("origin") == "rationale":
            text = f"When using strategy `{name}`: {text}"
        add(code, fb["stage"], "observed" if held else "hypothesis", evidence, kind="skill-feedback",
            title=f"The agent had to adapt the {part}", generalisation=text, source="agent",
            skill=fb.get("skill") if fb.get("skill") in STAGE_SKILL.values() else None,
            facts={"stages": "strategy, test-generation" if fb["stage"] == "strategy" else fb["stage"],
                   "trigger": feats["trigger"], "timing": feats["timing"], "frameworks": feats["frameworks"]})
    # 7. the model's reflection on the whole run (asr.skills.reflection): graded by the framework from the
    #    facts it cites; lessons about the tooling are notes for the developer, not for the experience
    for rl in (run.get("reflection") or {}).get("lessons") or []:
        if rl.get("kind") == "framework":
            continue
        stage = rl.get("stage") or "test-generation"
        slug = re.sub(r"[^a-z0-9]+", "-", str(rl.get("title", "")).lower()).strip("-")[:40] or "lesson"
        text = rl.get("lesson", "") + (f" Applies when: {rl['applies_when']}" if rl.get("applies_when") else "")
        evidence = list(rl.get("evidence_text") or [])
        if rl.get("superseded"):
            evidence.append(f"corrects an earlier belief of the run: {rl['superseded']}")
        evidence.append(f"graded {rl.get('confidence')}: {rl.get('graded', '')}")
        add(f"reflection:{stage}:{slug}", stage, rl.get("confidence") or "hypothesis", evidence,
            kind=f"reflection-{rl.get('kind', 'check')}", title=str(rl.get("title") or slug),
            generalisation=text, source="reflection",
            skill=rl.get("skill") if rl.get("skill") in STAGE_SKILL.values() else None,
            facts={"stages": stage, "trigger": feats["trigger"], "timing": feats["timing"],
                   "frameworks": feats["frameworks"], "reflection": rl.get("kind", "check")})
    # one lesson per (skill, code) and run: merge evidence
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    rank = {"confirmed": 0, "observed": 1, "hypothesis": 2, "refuted": 3}
    for l in found:
        key = (l["skill"], l["code"])
        if key in merged:
            m = merged[key]
            m["evidence"] += [e for e in l["evidence"] if e not in m["evidence"]]
            if rank[l["confidence"]] < rank[m["confidence"]]:
                m["confidence"] = l["confidence"]
        else:
            merged[key] = l
    return list(merged.values())


def extract_lessons(run_id: str, force: bool = False) -> list[Path]:
    run_dir = find_run_dir(run_id)
    if not run_dir:
        raise FileNotFoundError(run_id)
    run = read_json(run_dir / "run.json")
    ev = read_json(run_dir / "evaluation.json") or {}
    if run["task"].get("split") == "heldout" and not force:
        raise PermissionError("task is in the held-out split; lessons from it would contaminate evaluation")
    versions = {s["name"]: s["version"] for s in run.get("skills", [])}
    found = candidate_lessons(run, ev)
    existing = _existing_lessons()
    # re-extraction replaces this run's still-open lessons; addressed ones are history and stay
    for meta, p in existing:
        if meta.get("run") == run_id and meta.get("status") in ("open", "refuted"):
            p.unlink()
    others = [(m, p) for m, p in existing if m.get("run") != run_id]
    paths = []
    for i, l in enumerate(found, 1):
        lid = f"{run_id}-L{i}"
        earlier = [m.get("id") for m, _ in others if m.get("code") == l["code"] and m.get("skill") == l["skill"]]
        meta = {"id": lid, "run": run_id, "task": run["task"]["id"], "skill": l["skill"],
                "skill_version": versions.get(l["skill"], "?"), "kind": l["kind"], "code": l["code"],
                "stage": l["stage"], "confidence": l["confidence"], "source": l["source"],
                "recurrence": len(earlier) + 1, "created": now_iso(),
                "status": "refuted" if l["confidence"] == "refuted" else "open", **(l.get("facts") or {})}
        if earlier:
            meta["seen_in"] = earlier
        evidence = "\n".join(f"- {e}" for e in l["evidence"]) or "- (none recorded)"
        recurrence = (f"\n\n## Recurrence\n\nThe same finding was recorded for this skill in {len(earlier)} earlier "
                      f"lesson(s): {', '.join(earlier)}." if earlier else "")
        body = (f"# {l['title']}\n\n" + (f"{l['summary']}\n\n" if l.get("summary") else "")
                + f"## Confidence: {l['confidence']}\n\n{CONFIDENCE_NOTE[l['confidence']]}\n\n"
                f"## Evidence\n\n{evidence}{recurrence}\n\n## Candidate generalisation\n\n{l['generalisation']}\n\n"
                "Lessons must be generalised before they enter a skill: never copy task-specific facts "
                "(file names, the reference fix) into skill text.\n")
        p = lessons_dir() / f"{lid}.md"
        write_text(p, _fm(meta) + body)
        paths.append(p)
    return paths


def lesson_summary() -> list[dict[str, Any]]:
    """Open lessons grouped by (skill, code): how often, from which runs, with which confidence."""
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for meta, _ in _existing_lessons():
        if meta.get("status") != "open":
            continue
        key = (meta.get("skill", "?"), str(meta.get("code", "?")))
        g = groups.setdefault(key, {"skill": key[0], "code": key[1], "lessons": [], "runs": set(), "confidence": {}})
        g["lessons"].append(meta.get("id"))
        g["runs"].add(meta.get("run"))
        c = meta.get("confidence", "observed")
        g["confidence"][c] = g["confidence"].get(c, 0) + 1
    return sorted(({**g, "runs": sorted(g["runs"])} for g in groups.values()),
                  key=lambda g: (-len(g["runs"]), g["skill"], g["code"]))


def load_lesson(lid: str) -> tuple[dict[str, Any], str]:
    p = lessons_dir() / f"{lid}.md"
    return split_frontmatter(p.read_text(encoding="utf-8"))


def bump(version: str, part: str = "minor") -> str:
    major, minor, patch = (int(x) for x in (version.split(".") + ["0", "0"])[:3])
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    return f"{major}.{minor + 1}.0"


PROPOSE_PROMPT = """You maintain a versioned skill used by an automated interruption-safety testing and repair agent.
Propose a revision of the skill text that addresses the lessons below. Rules:
- Generalise: no repository names, file names or reference-fix code from the evidence.
- Keep the existing structure; add or sharpen rules; keep it concise.
- Do not change the frontmatter.
- Respect each lesson's confidence: "confirmed" lessons may become rules; "observed" ones only where the
  generalisation follows from the evidence; "hypothesis" lessons only as checks to perform, never as facts.

## Current skill `{name}` v{version}
```markdown
{body}
```

## Lessons
{lessons}

Return the COMPLETE new skill body (without frontmatter) in ONE ```markdown block, then a ```json block
{{"summary": "<one line for the CHANGELOG>"}}.
"""


def propose(lesson_ids: list[str], provider=None, body: str | None = None, summary: str | None = None,
            allow_hypotheses: bool = False) -> Path:
    lessons = [load_lesson(l) for l in lesson_ids]
    closed = [m["id"] for m, _ in lessons if m.get("status", "open") != "open"]
    if closed:
        raise ValueError(f"lessons are not open (already addressed or refuted): {closed}")
    weak = [m["id"] for m, _ in lessons if m.get("confidence") == "hypothesis"]
    if weak and not allow_hypotheses:
        raise ValueError(f"lessons {weak} are unconfirmed hypotheses; confirm them first (hidden evaluation or "
                         "recurrence in further runs) or pass allow_hypotheses / --allow-hypotheses deliberately")
    skills = {m["skill"] for m, _ in lessons}
    if len(skills) != 1:
        raise ValueError(f"lessons target different skills: {skills}")
    name = skills.pop()
    skill = load_skill(layout().skills / name)
    if body is None:
        if provider is None:
            raise ValueError("either a provider (LLM-drafted proposal) or a body (manual) is needed")
        from asr.llm.parsing import code_blocks, extract_json
        text = "\n\n".join(f"### {m['id']} ({m['kind']}, confidence: {m.get('confidence', 'observed')}, "
                           f"seen in {m.get('recurrence', 1)} run(s))\n{b}" for m, b in lessons)
        reply = provider.complete("You are a careful technical editor.",
                                  PROPOSE_PROMPT.format(name=name, version=skill.version, body=skill.body, lessons=text),
                                  "skill-proposal").text
        blocks = code_blocks(reply, "markdown")
        if not blocks:
            raise ValueError("model returned no markdown block")
        body = max(blocks, key=len)
        try:
            summary = extract_json(reply.split(blocks[-1])[-1]).get("summary")
        except ValueError:
            summary = None
    pid = f"P-{now_iso()[:10]}-{name}-{len(list(proposals_dir().glob('P-*'))) + 1}"
    d = proposals_dir() / pid
    d.mkdir(parents=True)
    old = (skill.path / "SKILL.md").read_text(encoding="utf-8")
    meta_old, _ = split_frontmatter(old)
    new_version = bump(skill.version)
    new_text = old.split("---", 2)
    new_full = "---" + new_text[1].replace(f"version: {skill.version}", f"version: {new_version}") + "---\n" + body.strip() + "\n"
    write_text(d / "SKILL.md.new", new_full)
    diff = "".join(difflib.unified_diff(old.splitlines(True), new_full.splitlines(True), f"a/skills/{name}/SKILL.md", f"b/skills/{name}/SKILL.md"))
    write_text(d / "diff.patch", diff)
    runs = sorted({m["run"] for m, _ in lessons})
    meta = {"id": pid, "skill": name, "from_version": skill.version, "to_version": new_version,
            "lessons": lesson_ids, "runs": runs, "status": "proposed", "created": now_iso()}
    write_text(d / "proposal.md", _fm(meta) + f"# Proposal {pid}\n\n{summary or 'Revision addressing the linked lessons.'}\n\n"
               "Review `diff.patch`, edit `SKILL.md.new` if needed, then run `asr skills apply " + pid + "`.\n")
    return d


def load_proposal_meta(pid: str) -> dict[str, Any]:
    p = proposals_dir() / pid / "proposal.md"
    if not p.exists():
        raise FileNotFoundError(f"proposal {pid} not found")
    meta, _ = split_frontmatter(p.read_text(encoding="utf-8"))
    return meta


def set_proposal_status(pid: str, status: str) -> None:
    p = proposals_dir() / pid / "proposal.md"
    text = p.read_text(encoding="utf-8")
    old = load_proposal_meta(pid).get("status")
    p.write_text(text.replace(f"status: {old}", f"status: {status}", 1), encoding="utf-8", newline="\n")


def apply_proposal(pid: str, unevaluated_reason: str | None = None) -> str:
    """Apply a proposal - a human decision. Normally the proposal must have been *accepted* after an
    assessment (``asr skills decide``); applying an unassessed proposal needs a written reason, which
    is recorded in the CHANGELOG. Rejected proposals are never applied."""
    d = proposals_dir() / pid
    meta, body = split_frontmatter((d / "proposal.md").read_text(encoding="utf-8"))
    status = meta.get("status")
    if status == "accepted":
        pass
    elif status in ("proposed", "assessed") and unevaluated_reason and unevaluated_reason.strip():
        pass
    elif status in ("proposed", "assessed"):
        raise ValueError(f"proposal {pid} is '{status}': assess it (asr skills assess) and record a decision "
                         "(asr skills decide), or apply it with an explicit unevaluated reason")
    else:
        raise ValueError(f"proposal {pid} is {status}")
    name = meta["skill"]
    sdir = layout().skills / name
    current = load_skill(sdir)
    if current.version != meta["from_version"]:
        raise ValueError(f"skill is at {current.version}, proposal was made against {meta['from_version']}")
    hist = sdir / "history" / current.version
    hist.mkdir(parents=True, exist_ok=True)
    for f in sdir.iterdir():
        if f.is_file() and f.name != "CHANGELOG.md":
            shutil.copy2(f, hist / f.name)
    shutil.copy2(d / "SKILL.md.new", sdir / "SKILL.md")
    new = load_skill(sdir)
    summary = body.split("\n\n")[1] if "\n\n" in body else ""
    cl = sdir / "CHANGELOG.md"
    text = cl.read_text(encoding="utf-8")
    head, _, rest = text.partition("\n## ")
    decision = read_json(d / "decision.json") or {}
    if status == "accepted":
        assessed = (f"- Assessment: `{decision.get('assessment')}` verdict **{decision.get('verdict')}**"
                    + (" (accepted with override)" if decision.get("override") else "")
                    + f"; decision note: {decision.get('note') or '-'}\n")
    else:
        assessed = f"- Applied WITHOUT assessment; reason: {unevaluated_reason.strip()}\n"
    entry = (f"\n## {new.version} - {now_iso()[:10]}\n- {summary.strip()}\n- Proposal: `knowledge/proposals/{pid}`\n"
             f"- Lessons: {', '.join(meta['lessons'])}\n- Evidence runs: {', '.join(meta['runs'])}\n" + assessed)
    cl.write_text(head.rstrip() + "\n" + entry + ("\n## " + rest if rest else ""), encoding="utf-8", newline="\n")
    (d / "proposal.md").write_text((d / "proposal.md").read_text(encoding="utf-8").replace(
        f"status: {status}", f"status: applied\napplied: {now_iso()}", 1), encoding="utf-8", newline="\n")
    for lid in meta["lessons"]:
        p = lessons_dir() / f"{lid}.md"
        p.write_text(p.read_text(encoding="utf-8").replace("status: open", f"status: addressed-by {pid}"), encoding="utf-8", newline="\n")
    return new.version


def compare_runs(task: str | None = None) -> list[dict[str, Any]]:
    """Group runs by (task, skill-version set) for cross-version comparison."""
    from asr.records import list_runs
    groups: dict[tuple, dict[str, Any]] = {}
    for r in list_runs():
        if task and r["task"] != task:
            continue
        key = (r["task"], json.dumps(r["skills"], sort_keys=True))
        g = groups.setdefault(key, {"task": r["task"], "skills": r["skills"], "runs": 0, "test_reproduces_bug": 0,
                                    "repair_validated": 0, "hidden_pass": 0, "agent_mutation_scores": []})
        g["runs"] += 1
        o, e = r.get("outcome") or {}, r.get("evaluation") or {}
        g["test_reproduces_bug"] += bool(o.get("test_reproduces_bug"))
        g["repair_validated"] += bool(o.get("repair_validated"))
        g["hidden_pass"] += bool(e.get("hidden_tests_pass_on_agent_repair"))
        if e.get("agent_test_mutation_score") is not None:
            g["agent_mutation_scores"].append(e["agent_test_mutation_score"])
    return list(groups.values())
