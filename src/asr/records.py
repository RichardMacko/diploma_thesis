"""Structured experiment records (``run.json``, ``evaluation.json``) and the Markdown report."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from asr.paths import layout
from asr.util import git, read_json


def framework_revision() -> dict[str, Any]:
    root = layout().root
    try:
        commit = git("rev-parse", "HEAD", cwd=root).strip()
        dirty = bool(git("status", "--porcelain", "--", "src", "skills", "tasks", cwd=root, check=False).strip())
    except Exception:  # noqa: BLE001
        commit, dirty = None, None
    from asr import __version__
    return {"version": __version__, "git_commit": commit, "uncommitted_changes": dirty}


def run_index_dir() -> Path:
    d = layout().workspace / "runs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def find_run_dir(run_id: str) -> Path | None:
    ptr = read_json(run_index_dir() / f"{run_id}.json")
    if ptr and Path(ptr["dir"]).exists():
        return Path(ptr["dir"])
    for p in (layout().workspace / "projects").glob(f"*/shadow/experiments/{run_id}"):
        return p
    return None


def list_runs() -> list[dict[str, Any]]:
    out = []
    for p in sorted((layout().workspace / "projects").glob("*/shadow/experiments/*/run.json"), reverse=True):
        r = read_json(p) or {}
        ev = read_json(p.parent / "evaluation.json") or {}
        out.append({"run_id": r.get("run_id"), "task": (r.get("task") or {}).get("id"),
                    "project": (r.get("task") or {}).get("project"), "status": r.get("status"),
                    "started": r.get("started"), "seconds": r.get("seconds"),
                    "provider": (r.get("provider") or {}).get("provider"),
                    "model": ", ".join((r.get("llm") or {}).get("models", [])) or (r.get("provider") or {}).get("model"),
                    "outcome": r.get("outcome"), "evaluation": ev.get("summary"),
                    "skills": {s["name"]: s["version"] for s in r.get("skills", [])}, "dir": str(p.parent),
                    "kind": r.get("kind") or "task", "cost_usd": ((r.get("usage") or r.get("llm") or {}).get("cost_usd"))})
    return sorted(out, key=lambda r: r.get("started") or "", reverse=True)


def _yn(v) -> str:
    return {True: "yes", False: "no", None: "n/a"}.get(v, str(v))


def render_report(run: dict[str, Any], evaluation: dict[str, Any] | None) -> str:
    t = run.get("task", {})
    a = run.get("agent", {})
    o = run.get("outcome", {})
    L = [f"# Experiment {run['run_id']}", "",
         f"- **Task:** `{t.get('id')}` - {t.get('bug_title')}",
         f"- **Upstream:** {t.get('repository')} @ `{t.get('revision', '')[:12]}`",
         f"- **Status:** {run.get('status')} ({run.get('seconds')} s)",
         f"- **Model:** {run.get('provider', {}).get('provider')} / {', '.join(run.get('llm', {}).get('models', [])) or run.get('provider', {}).get('model')}"
         f" - {run.get('llm', {}).get('calls')} calls, cost ${run.get('llm', {}).get('cost_usd')}",
         f"- **Executor:** {run.get('environment', {}).get('executor')} {run.get('environment', {}).get('image', '')}",
         f"- **Framework:** {run.get('framework', {}).get('version')} @ {str(run.get('framework', {}).get('git_commit'))[:10]}"
         f" (uncommitted changes: {_yn(run.get('framework', {}).get('uncommitted_changes'))})",
         "- **Skills:** " + ", ".join(f"{s['name']}@{s['version']}" for s in run.get("skills", [])), ""]
    if run.get("error"):
        L += ["## Error", "", "```", run["error"], "```", ""]
    L += ["## Outcome (agent-side, real executions)", "",
          "| Check | Result |", "|---|---|",
          f"| Test reproduces bug on buggy snapshot | {_yn(o.get('test_reproduces_bug'))} |",
          f"| Repair makes the test pass (stable) | {_yn(o.get('repair_validated'))} |",
          f"| Mutation score of final test on repaired code | {o.get('mutation_score')} ({o.get('mutation_counts')}) |",
          f"| Test improvement iterations accepted | {o.get('improvements_accepted')} |",
          f"| Regression validation | {o.get('regression_status')} |", ""]
    ex = o.get("exploratory")
    if ex:
        L += ["## Exploratory outcome (no oracle)", "", f"- **Finding {ex['verdict']}** - {ex['note']}",
              f"- Repair: {'kept as `' + ex['repair_patch'] + '`' if ex.get('repair_patch') else 'none validated'}", ""]
    an = a.get("analysis", {}).get("model", {})
    if an:
        L += ["## Analysis", "", f"- Trigger: **{an.get('trigger')}**, timing: **{an.get('timing')}**, resource: **{an.get('resource')}**",
              f"- Consequences: {', '.join(an.get('consequences', []))}", f"- Summary: {an.get('summary')}", ""]
    st = a.get("strategy", {})
    if st:
        ch = st.get("choice", {})
        def _score(c):
            adj = (c.get("experience") or {}).get("adjustment")
            rule = c.get("rule_score", c["score"])
            return f"`{c['name']}` ({rule}" + (f", experience {adj:+g} = {c['score']}" if adj else "") + ")"
        L += ["## Strategy selection", "", "Candidates (rule score" +
              (", experience adjustment" if any(c.get("experience") for c in st.get("candidates", [])) else "") + "): " +
              ", ".join(_score(c) for c in st.get("candidates", [])), "",
              f"Chosen: **{ch.get('strategy')}** - {ch.get('rationale')}", ""]
        for r in ch.get("rejected", []) or []:
            L.append(f"- rejected `{r.get('name')}`: {r.get('reason')}")
        L.append("")
    sel = run.get("skill_selection", {})
    if sel:
        L += ["## Skill selection per stage", ""]
        for stage, s in sel.items():
            L.append(f"- **{stage}**: " + ", ".join(f"{x['name']}@{x['version']}" for x in s.get("selected", [])))
        L.append("")
    ex = run.get("experience") or {}
    if ex.get("snapshot"):
        L += ["## Experience used (guidance from earlier experiments, not rules)", "",
              f"Experience version `{ex['snapshot']}` (mode {ex.get('mode')}; the copy is `experience.md` in this run's directory)", ""]
        for stage, items in (ex.get("used") or {}).items():
            for i in items:
                if i.get("used_for") == "strategy ranking":
                    L.append(f"- **{stage}**: `{i['strategy']}` score {i['adjustment']:+g} ({i['summary']}; runs "
                             f"{', '.join(i['runs'][:5])})")
                else:
                    L.append(f"- **{stage}**: {i.get('id', '')} `{i['code']}` [{i['confidence']}], relevance {i['relevance']} "
                             f"({'; '.join(i.get('why') or [])})")
        exs = (a.get("strategy") or {}).get("experience")
        if exs:
            L.append(f"- strategy by rules alone: `{exs['top_by_rules']}`; with experience: `{exs['top_with_experience']}`;"
                     f" chosen: `{(a.get('strategy') or {}).get('choice', {}).get('strategy')}`")
        if not ex.get("used"):
            L.append("- no lesson or strategy outcome was relevant to this run")
        mu = ex.get("model_use") or {}
        if mu:
            L += ["", "What the model says it did with the entries shown (its own claim):", ""]
            for purpose, u in mu.items():
                if not u.get("reported"):
                    L.append(f"- **{purpose}**: no report (shown: {', '.join(u.get('shown') or [])})")
                    continue
                used = "; ".join(f"{x['id']}: {x['how']}" for x in u.get("used") or []) or "none"
                ignored = ", ".join(x["id"] for x in u.get("ignored") or []) or "none"
                L.append(f"- **{purpose}**: used {used}. Ignored: {ignored}"
                         + (f". Not mentioned: {', '.join(u['not_mentioned'])}" if u.get("not_mentioned") else ""))
        for stage, items in (ex.get("omitted") or {}).items():
            L.append(f"- **{stage}**: left out for the size budget: {', '.join(i['id'] for i in items)}")
        L.append("")
    tg = a.get("test_generation", {})
    if tg:
        L += ["## Test generation", ""]
        for at in tg.get("attempts", []):
            L.append(f"- attempt {at['attempt']}: {'accepted' if at['accepted'] else 'rejected'} - {at['reason']}")
        L.append("")
    rp = a.get("repair", {})
    if rp:
        L += ["## Repair", ""]
        for at in rp.get("attempts", []):
            L.append(f"- attempt {at['attempt']}: {at.get('problem') or 'validated'}")
        if rp.get("rationale"):
            L += ["", f"Rationale: {rp['rationale']}"]
        if rp.get("patch"):
            L += ["", "```diff", rp["patch"].rstrip(), "```"]
        L.append("")
    im = a.get("improvement", {})
    if im:
        L += ["## Mutation-guided test improvement", "", f"Scope: {im.get('scope')}", "",
              "| Version / iteration | Event | Mutation summary | Notes |", "|---|---|---|---|"]
        for h in im.get("history", []):
            s = h.get("summary") or {}
            note = "; ".join(h.get("reasons", []) or []) or ", ".join(
                f"{v.get('mutant')}: {v.get('verdict')}" for v in h.get("verdicts", []) or [])
            L.append(f"| {h.get('version', h.get('iteration'))} | {h.get('event')} | "
                     f"killed {s.get('killed')}/{(s.get('killed') or 0) + (s.get('survived') or 0)} | {note[:200]} |")
        L += ["", "| Mutant | Operator | Function | Status | Note |", "|---|---|---|---|---|"]
        for r in im.get("final_results", []):
            L.append(f"| {r['id']} | {r['operator']} | {r['function']} | {r['status']} | {r.get('note', '')[:120]} |")
        L.append("")
    rg = a.get("regression", {})
    if rg:
        L += ["## Regression validation", "", f"- Selection: {', '.join(rg.get('selection', []))}",
              f"- Baseline: {rg.get('baseline')}", f"- Repaired: {rg.get('repaired')}",
              f"- Confirmed regressions: {rg.get('confirmed_regressions')}",
              f"- Pre-existing failures: {len(rg.get('preexisting_failures', []))}", ""]
    rv = a.get("review", {})
    if rv:
        L += ["## Review (model)", "", f"- Restored invariants: {rv.get('restored_invariants')}",
              f"- Mechanism: {rv.get('mechanism')}", f"- Risk on normal path: {rv.get('non_interrupted_path_risk')}",
              f"- Sibling paths: {rv.get('sibling_paths')}", f"- Unverified: {rv.get('unverified')}",
              f"- Confidence: {rv.get('confidence')}", ""]
    if evaluation:
        s = evaluation.get("summary", {})
        L += ["## Hidden evaluation (oracle; not visible to the agent)", "",
              f"Reference fix: `{evaluation.get('fix_revision', '')[:12]}` {evaluation.get('fix_reference', '')}", "",
              "| Check | Result |", "|---|---|",
              f"| Agent test on upstream buggy / fixed | {s.get('agent_test_verdict')} |",
              f"| Agent test vs. mutants of upstream fix | {s.get('agent_test_mutation')} |",
              f"| Hidden upstream tests vs. same mutants | {s.get('hidden_test_mutation')} |",
              f"| Hidden upstream tests on agent repair | {_yn(s.get('hidden_tests_pass_on_agent_repair'))} |",
              f"| Oracle sanity (hidden tests fail on buggy) | {_yn(s.get('oracle_valid'))} |",
              f"| Agent changed the same functions as upstream | {_yn(s.get('same_functions'))} |", ""]
        fails = (evaluation.get("hidden_tests_on_agent_repair") or {}).get("failures") or []
        for f in fails[:3]:
            L += [f"Hidden test failure `{f['nodeid']}` ({f['kind']}):", "```", f["message"][:1200], "```", ""]
        um = evaluation.get("upstream_mutation", {})
        if um.get("agent_test"):
            L += ["| Upstream mutant | Operator | Function | Agent test | Hidden tests |", "|---|---|---|---|---|"]
            hidden = {r["id"]: r["status"] for r in (um.get("hidden_tests") or {}).get("results", [])}
            for r in um["agent_test"]["results"]:
                L.append(f"| {r['id']} | {r['operator']} | {r['function']} | {r['status']} | {hidden.get(r['id'], 'n/a')} |")
            L.append("")
    L += render_diagnosis(run.get("diagnosis"), (evaluation or {}).get("corroboration"))
    L += render_reflection(run.get("reflection"))
    L += render_learning(run.get("learning"))
    L += ["## Limitations of this run", "",
          "- Mutation results cover only the implemented operators within the stated scope; survivors may be equivalent.",
          "- Agent-side validation uses the agent's own repair as the 'fixed' version; ground truth is only in the hidden evaluation.",
          "- Results of a single run with a stochastic model; repeat runs before drawing conclusions.", ""]
    return "\n".join(L)


def render_reflection(refl: dict[str, Any] | None) -> list[str]:
    if not refl:
        return []
    L = ["## Reflection (a model read the whole run, after it)", ""]
    if refl.get("skipped"):
        return L + [f"- Skipped: {refl['skipped']}.", ""]
    if refl.get("error"):
        return L + [f"- Failed: {refl['error']}. Retry with `asr reflect <run>`.", ""]
    lessons = refl.get("lessons") or []
    if not lessons:
        return L + [f"- No lessons: {refl.get('nothing_to_learn_because') or 'the run teaches nothing new'}.", ""]
    L.append(f"From {refl.get('facts')} numbered facts of the run. The confidence is set by the framework from the "
             "cited facts, not by the model; nothing here is in the experience until you add it in `asr review`.")
    L.append("")
    for l in lessons:
        note = " (note for the framework developer)" if l.get("kind") == "framework" else ""
        L += [f"### {l['title']}{note}", "",
              f"*{l['kind']}, {l['stage']}{', skill ' + l['skill'] if l.get('skill') else ''} - {l['confidence']}: "
              f"{l.get('graded', '')}*", "", l["lesson"], ""]
        if l.get("applies_when"):
            L.append(f"- Applies when: {l['applies_when']}")
        if l.get("superseded"):
            L.append(f"- Corrects an earlier belief of the run: {l['superseded']}")
        L.append(f"- Evidence: {', '.join(l.get('evidence') or []) or 'none valid'}"
                 + (f" (unknown ids ignored: {', '.join(l['unknown_evidence'])})" if l.get("unknown_evidence") else ""))
        L.append("")
    return L


def render_learning(learning: dict[str, Any] | None) -> list[str]:
    if not learning:
        return []
    L = ["## What this run can teach (waits for your review)", ""]
    if not learning.get("recorded"):
        return L + [f"- No lessons are recorded from this run: {learning.get('reason')}.", ""]
    pending = learning.get("pending") or []
    if not pending:
        return L + ["- Nothing new for the experience (the run's records are in `knowledge/lessons/`).", ""]
    labels = {"new": "new", "known": "already in the experience (adds evidence)", "contradicts": "contradicts the experience"}
    for p in pending:
        L.append(f"- `{p['id']}` {p['title']} - {labels.get(p['status'], p['status'])}, {p['confidence']}")
    return L + ["", "Decide with `asr review` (or the Review page of the web UI). Nothing enters the experience "
                "without your decision.", ""]


def render_diagnosis(diagnosis: dict[str, Any] | None, corroboration: list[dict[str, Any]] | None) -> list[str]:
    if not diagnosis:
        return []
    L = ["## Diagnosis (agent side, deterministic)", "",
         f"- **Primary cause:** {diagnosis.get('primary') or 'none (no blocking finding)'}",
         f"- **Open hypotheses:** {', '.join(diagnosis.get('hypotheses') or []) or 'none'}"]
    eff = diagnosis.get("efficiency") or {}
    if eff.get("executions"):
        groups = ", ".join(f"{k} {v['runs']}x/{v['seconds']}s" for k, v in (eff.get("by_group") or {}).items())
        L.append(f"- **Executions:** {eff['executions']} in {eff.get('seconds')} s ({groups})")
    L.append("")
    if diagnosis.get("findings"):
        L += ["| Severity | Finding | Status | Summary |", "|---|---|---|---|"]
        for f in diagnosis["findings"]:
            status = f["status"] + (" (model claim)" if f.get("model_claim") else "")
            L.append(f"| {f['severity']} | `{f['code']}` | {status} | {f['summary']} |")
        L.append("")
        for f in diagnosis["findings"]:
            if f["severity"] == "info":
                continue
            L.append(f"**`{f['code']}`** - evidence:")
            L += [f"- {e}" for e in f.get("evidence", [])[:4]]
            if f.get("suggestion"):
                L.append(f"- *suggestion:* {f['suggestion']}")
            L.append("")
    if corroboration:
        L += ["### Corroboration by the hidden evaluation (curator only)", ""]
        for c in corroboration:
            rel = "; ".join(x for x in (f"confirms {', '.join(c['confirms'])}" if c.get("confirms") else "",
                                        f"refutes {', '.join(c['refutes'])}" if c.get("refutes") else "") if x)
            L.append(f"- **`{c['code']}`** ({c['status']}): {c['summary']}" + (f" - {rel}" if rel else ""))
        L.append("")
    return L


def summarize_evaluation(ev: dict[str, Any]) -> dict[str, Any]:
    um = ev.get("upstream_mutation", {})
    agent_m = (um.get("agent_test") or {}).get("summary")
    hidden_m = (um.get("hidden_tests") or {}).get("summary")
    fmt = lambda s: f"{s['killed']}/{s['killed'] + s['survived']} killed" if s else "n/a"  # noqa: E731
    verdict = (ev.get("agent_test") or {}).get("verdict")
    agent_fmt = fmt(agent_m)
    if verdict == "fails-on-fixed" and agent_m:
        # a test that fails on the reference fix "kills" every mutant of it: the score means nothing
        agent_fmt, agent_m = f"n/a (agent test fails on the reference fix; raw {agent_fmt})", None
    return {"agent_test_verdict": verdict,
            "agent_test_mutation": agent_fmt, "agent_test_mutation_score": agent_m and agent_m["score"],
            "hidden_test_mutation": fmt(hidden_m), "hidden_test_mutation_score": hidden_m and hidden_m["score"],
            "hidden_tests_pass_on_agent_repair": (ev.get("hidden_tests_on_agent_repair") or {}).get("passed"),
            "oracle_valid": (ev.get("hidden_tests_on_buggy") or {}).get("oracle_valid"),
            "same_functions": (ev.get("patch_comparison") or {}).get("same_functions")}
