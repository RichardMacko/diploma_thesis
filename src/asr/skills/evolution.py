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


def extract_lessons(run_id: str, force: bool = False) -> list[Path]:
    run_dir = find_run_dir(run_id)
    if not run_dir:
        raise FileNotFoundError(run_id)
    run = read_json(run_dir / "run.json")
    ev = read_json(run_dir / "evaluation.json") or {}
    if run["task"].get("split") == "heldout" and not force:
        raise PermissionError("task is in the held-out split; lessons from it would contaminate evaluation")
    versions = {s["name"]: s["version"] for s in run.get("skills", [])}
    agent = run.get("agent", {})
    found: list[dict[str, Any]] = []

    # 1. hidden reference tests failed on the agent's repair -> repair skill
    hr = ev.get("hidden_tests_on_agent_repair") or {}
    if hr and not hr.get("passed"):
        msgs = "; ".join(f"{f['nodeid']} ({f['kind']}): {f['message'].splitlines()[0][:200]}" for f in hr.get("failures", []))
        found.append({"skill": "interruption-safety-repair-patterns", "kind": "failure",
                      "title": "Repair passed the agent's own test but failed the reference tests",
                      "evidence": msgs,
                      "generalisation": "The agent-side test did not encode every invariant the reference tests check; "
                                        "repair patterns should name the invariant the repair missed."})
    # 2. agent test missed mutants of the upstream fix that hidden tests kill -> test skills
    um = ev.get("upstream_mutation") or {}
    a_res = {r["id"]: r for r in (um.get("agent_test") or {}).get("results", [])}
    h_res = {r["id"]: r for r in (um.get("hidden_tests") or {}).get("results", [])}
    for mid, r in a_res.items():
        if r["status"] == "survived":
            ref = h_res.get(mid, {}).get("status")
            found.append({"skill": "invariant-test-generation", "kind": "failure",
                          "title": f"Generated test misses `{r['operator']}` mutant ({'reference test kills it' if ref == 'killed' else 'reference test also misses it'})",
                          "evidence": f"{mid} {r['operator']} in {r['function']}: {r['description']}",
                          "generalisation": f"Tests should assert the property probed by `{r['operator']}`."})
    # 3. test generation needed retries because the test itself was broken
    for at in (agent.get("test_generation") or {}).get("attempts", []):
        if not at["accepted"] and "error in the test itself" in at["reason"]:
            found.append({"skill": "invariant-test-generation", "kind": "failure",
                          "title": "Generated test was rejected because of an error in the test itself",
                          "evidence": at["reason"], "generalisation": "Make the self-containment rules stricter."})
    # 4. improvement loop: accepted refinements are positive evidence for the survivor->strategy map
    for h in (agent.get("improvement") or {}).get("history", []):
        if h.get("event") == "accepted":
            strategies = sorted({v.get("strategy") for v in h.get("verdicts", []) if v.get("strategy")})
            found.append({"skill": "test-evaluation-mutation", "kind": "success",
                          "title": f"Survivor-driven refinement killed {h.get('newly_killed')}",
                          "evidence": f"strategies {strategies}\n\n" + "\n".join(
                              f"- {v.get('mutant')} ({v.get('verdict')}): {v.get('reason', '')}" for v in h.get("verdicts", [])),
                          "generalisation": "Keep this operator->strategy mapping."})
        elif h.get("event") == "rejected":
            found.append({"skill": "test-evaluation-mutation", "kind": "failure",
                          "title": "Proposed test refinement was rejected", "evidence": "; ".join(h.get("reasons", [])),
                          "generalisation": "Refinements must keep bug detection and existing kills."})
    paths = []
    for i, l in enumerate(found, 1):
        lid = f"{run_id}-L{i}"
        meta = {"id": lid, "run": run_id, "task": run["task"]["id"], "skill": l["skill"],
                "skill_version": versions.get(l["skill"], "?"), "kind": l["kind"], "created": now_iso(), "status": "open"}
        body = (f"# {l['title']}\n\n## Evidence\n\n{l['evidence']}\n\n## Candidate generalisation\n\n{l['generalisation']}\n\n"
                "Lessons must be generalised before they enter a skill: never copy task-specific facts "
                "(file names, the reference fix) into skill text.\n")
        p = lessons_dir() / f"{lid}.md"
        write_text(p, _fm(meta) + body)
        paths.append(p)
    return paths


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

## Current skill `{name}` v{version}
```markdown
{body}
```

## Lessons
{lessons}

Return the COMPLETE new skill body (without frontmatter) in ONE ```markdown block, then a ```json block
{{"summary": "<one line for the CHANGELOG>"}}.
"""


def propose(lesson_ids: list[str], provider=None, body: str | None = None, summary: str | None = None) -> Path:
    lessons = [load_lesson(l) for l in lesson_ids]
    skills = {m["skill"] for m, _ in lessons}
    if len(skills) != 1:
        raise ValueError(f"lessons target different skills: {skills}")
    name = skills.pop()
    skill = load_skill(layout().skills / name)
    if body is None:
        if provider is None:
            raise ValueError("either a provider (LLM-drafted proposal) or a body (manual) is needed")
        from asr.llm.parsing import code_blocks, extract_json
        text = "\n\n".join(f"### {m['id']} ({m['kind']})\n{b}" for m, b in lessons)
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


def apply_proposal(pid: str) -> str:
    d = proposals_dir() / pid
    meta, body = split_frontmatter((d / "proposal.md").read_text(encoding="utf-8"))
    if meta.get("status") != "proposed":
        raise ValueError(f"proposal {pid} is {meta.get('status')}")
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
    entry = (f"\n## {new.version} - {now_iso()[:10]}\n- {summary.strip()}\n- Proposal: `knowledge/proposals/{pid}`\n"
             f"- Lessons: {', '.join(meta['lessons'])}\n- Evidence runs: {', '.join(meta['runs'])}\n")
    cl.write_text(head.rstrip() + "\n" + entry + ("\n## " + rest if rest else ""), encoding="utf-8", newline="\n")
    (d / "proposal.md").write_text((d / "proposal.md").read_text(encoding="utf-8").replace("status: proposed", f"status: applied\napplied: {now_iso()}"),
                                   encoding="utf-8", newline="\n")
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
