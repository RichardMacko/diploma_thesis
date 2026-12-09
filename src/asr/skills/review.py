"""The human review between experiments: records -> (you decide) -> experience -> (evidence + you) -> skills.

Three layers, each with its own place and its own gate:

1. **Records** - ``knowledge/lessons/*.md``. Written automatically after every development run
   (``learn_from_run``), and re-written for earlier runs whenever the lesson rules change
   (``LESSON_RULES_VERSION``). Anything worth noting goes here, also unconfirmed suspicions; nobody has
   to read them.
2. **Experience** - ``knowledge/experience.md``, ONE human-readable file that the agent reads at the
   start of every run. Only what a person approved in ``asr review`` (or wrote by hand) is in it.
3. **Skills** - ``skills/``. Changed only through proposal -> assessment -> decision -> apply
   (``asr.skills.evolution`` / ``asr.skills.assessment``); ``asr review`` only points out experience
   entries that have enough evidence to be worth a proposal.

``asr review`` groups the records of all runs into *candidates* (the same finding from several runs is
one candidate with several runs as evidence) and compares each with the experience file:

* **new** - nothing like it in the experience yet;
* **known** - the experience already has this entry; adding only appends the new runs as evidence;
* **contradicts** - a strategy result opposite to an entry for the same kind of bug.

Decisions are kept in ``knowledge/review.json`` per (candidate, run), so a rejected finding comes back
only when a *new* run shows it again.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date
from pathlib import Path
from typing import Any

from asr.agent.experience import experience_file, experience_id, parse_experience
from asr.paths import layout
from asr.records import find_run_dir, list_runs
from asr.skills.evolution import LESSON_RULES_VERSION, _existing_lessons, extract_lessons
from asr.skills.experience import lesson_code
from asr.skills.frontmatter import split_frontmatter
from asr.util import now_iso, read_json, write_json

NOT_OFFERED = {"refinement-accepted"}   # bookkeeping of the improvement loop; nothing to tell the agent
RANK = {"confirmed": 0, "observed": 1, "hypothesis": 2}
OUTCOME_SIGN = {"valid-reproduction": 1, "reproduced-unverified": 1, "invalid-test": -1, "missed-bug": -1,
                "not-triggered": -1}
HEADER = """# Experience

Lessons from earlier experiments that a person approved. The agent reads this file at the start of
every run as guidance, not as rules (`--experience off` runs without it). `asr review` adds entries;
you may also edit or delete entries here by hand. Keep the text general: no file names, project names
or details of a reference fix.
"""
_STAGE_OF_CODE = {"strategy-outcome": "strategy"}


def review_file() -> Path:
    return layout().knowledge / "review.json"


def _state() -> dict[str, Any]:
    s = read_json(review_file()) or {}
    s.setdefault("decisions", {})
    s.setdefault("recorded", {})
    return s


def _save(state: dict[str, Any]) -> None:
    write_json(review_file(), state)


# -- layer 1: records ----------------------------------------------------------------------------------------

def why_not_recorded(run: dict[str, Any]) -> str | None:
    """None if lessons may be recorded from this run, else the reason."""
    if (run.get("task") or {}).get("split") == "heldout":
        return "held-out task (never learned from)"
    if (run.get("config") or {}).get("replay_from") or (run.get("provider") or {}).get("provider") == "replay":
        return "replay of an earlier run (no new evidence)"
    if run.get("kind") == "repository":
        return None if run.get("status") == "finished" else f"run status {run.get('status')}"
    if run.get("status") not in ("agent-completed", "agent-incomplete"):
        return f"run status {run.get('status')}"
    return None


def refresh_records() -> list[str]:
    """Record lessons for every eligible run not yet recorded with the current rules."""
    state, done = _state(), []
    for r in list_runs():
        run = read_json(Path(r["dir"]) / "run.json") or {}
        rid = run.get("run_id")
        if not rid or state["recorded"].get(rid) == LESSON_RULES_VERSION or why_not_recorded(run):
            continue
        try:
            extract_lessons(rid)
        except (FileNotFoundError, PermissionError, KeyError):
            continue
        state["recorded"][rid] = LESSON_RULES_VERSION
        done.append(rid)
    if done:
        _save(state)
    return done


def learn_from_run(run: dict[str, Any], replay: bool = False) -> dict[str, Any] | None:
    """Called at the end of a run: record its lessons and list what now waits for review."""
    reason = "replay of an earlier run (no new evidence)" if replay else why_not_recorded(run)
    if reason:
        return {"recorded": False, "reason": reason, "pending": []}
    rid = run["run_id"]
    paths = extract_lessons(rid)
    state = _state()
    state["recorded"][rid] = LESSON_RULES_VERSION
    _save(state)
    mine = [c for c in pending(refresh=False) if rid in c["pending_runs"]]
    return {"recorded": True, "records": [p.stem for p in paths],
            "pending": [{"id": c["id"], "title": c["title"], "status": c["status"],
                         "confidence": c["confidence"]} for c in mine]}


# -- candidates --------------------------------------------------------------------------------------------

def _key(meta: dict[str, Any], code: str) -> str:
    if code.startswith("strategy-outcome:"):
        return f"{code}|{meta.get('trigger') or '?'}|{meta.get('timing') or '?'}"
    return f"{meta.get('skill')}/{code}"


def _cid(key: str) -> str:
    return "R" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:5]


def _section(body: str, name: str) -> str:
    m = re.search(rf"## {re.escape(name)}\s*\n(.*?)(?=\n## |\Z)", body, re.S)
    return (m.group(1).strip() if m else "")


def _generalisation(body: str) -> str:
    text = _section(body, "Candidate generalisation")
    return text.split("\n\nLessons must be generalised")[0].strip()


def _list(v: Any) -> list[str]:
    if isinstance(v, list):
        return [str(x) for x in v if str(x)]
    return [x.strip() for x in str(v or "").strip("[]").split(",") if x.strip()]


def _specific_names(text: str) -> list[str]:
    """Words that look project-specific (paths, private names, task ids) - a hint to generalise."""
    hits = re.findall(r"[\w./-]+\.py\b|\b_[A-Za-z]\w+|\b[\w-]+-[0-9a-f]{7}\b", text)
    return sorted(set(hits))[:5]


def _features(items: list[dict[str, Any]]) -> dict[str, Any]:
    fw = sorted({f for i in items for f in _list(i["meta"].get("frameworks"))})
    first = lambda k: next((str(i["meta"].get(k)) for i in items if i["meta"].get(k)), "")  # noqa: E731
    return {"frameworks": fw, "trigger": first("trigger"), "timing": first("timing")}


_WORD = re.compile(r"[a-z][a-z0-9_]{2,}")
_STOP = set("the and for that this with when not are was its from but into then than only also have has will "
            "would should could does did can any all one each test tests".split())


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP}


def similar_entry(text: str, memory: list[dict[str, Any]], threshold: float = 0.3) -> dict[str, Any] | None:
    """The experience entry whose wording overlaps most with ``text`` (word Jaccard), if any is close."""
    mine, best, score = _words(text), None, 0.0
    for e in memory:
        other = _words(f"{e.get('title', '')} {e.get('text', '')}")
        if mine and other:
            j = len(mine & other) / len(mine | other)
            if j > score:
                best, score = e, j
    return best if best is not None and score >= threshold else None


def pending(refresh: bool = True) -> list[dict[str, Any]]:
    """What waits for a human decision, one candidate per finding, with its relation to the experience."""
    if refresh:
        refresh_records()
    state = _state()
    memory = parse_experience(experience_file().read_text(encoding="utf-8")) if experience_file().exists() else []
    by_key = {e["key"]: e for e in memory if e["key"]}
    tasks_of: dict[str, str] = {}
    groups: dict[str, list[dict[str, Any]]] = {}
    for meta, path in _existing_lessons():
        if meta.get("status") != "open":
            continue
        body = split_frontmatter(path.read_text(encoding="utf-8"))[1]
        code = lesson_code(meta, body)
        if code in NOT_OFFERED:
            continue
        run_id = str(meta.get("run"))
        if run_id not in tasks_of:
            d = find_run_dir(run_id)
            run = read_json(d / "run.json") if d else None
            if not run or why_not_recorded(run):       # e.g. a held-out lesson someone forced
                continue
            tasks_of[run_id] = (run.get("task") or {}).get("id") or str(meta.get("task"))
        title = next((l[2:].strip() for l in body.splitlines() if l.startswith("# ")), code)
        groups.setdefault(_key(meta, code), []).append(
            {"meta": meta, "code": code, "run": run_id, "task": tasks_of[run_id], "lesson": meta.get("id"),
             "title": title, "confidence": meta.get("confidence") or "observed",
             "evidence": [l[2:] for l in _section(body, "Evidence").splitlines() if l.startswith("- ")],
             "text": _generalisation(body)})
    out = []
    for key, items in groups.items():
        decided = state["decisions"].get(key, {})
        new_items = [i for i in items if i["run"] not in decided]
        if not new_items:
            continue
        best = min(items, key=lambda i: RANK.get(i["confidence"], 1))
        known = by_key.get(key)
        status, relation = ("known", f"already in the experience as {known['id']}") if known else ("new", "")
        meta = best["meta"]
        if not known and best["code"].startswith("strategy-outcome:"):
            sign = OUTCOME_SIGN.get(str(meta.get("result")), 0)
            for e in memory:
                if (e["kind"] == "strategy" and e["strategy"] == meta.get("strategy")
                        and e["features"]["trigger"] == str(meta.get("trigger") or "")
                        and e["features"]["timing"] == str(meta.get("timing") or "")
                        and OUTCOME_SIGN.get(e["result"], 0) * sign < 0):
                    status, relation = "contradicts", f"opposite result to {e['id']} for the same kind of bug"
                    break
        text = known["text"] if known else best["text"]
        kind = "strategy" if best["code"].startswith("strategy-outcome:") else "lesson"
        if best["code"].startswith("battery:"):
            from asr.skills.battery import merge as battery_merge, patterns as battery_patterns
            kind, text = "battery", best["text"]
            target = next((b for b in battery_patterns() if b["key"] == best["code"]), None)
            if target:                    # show (and write) the improved pattern as a whole
                text = battery_merge(target["text"], best["text"])
            status, relation = ("known", f"improves battery pattern {target['id']} ({target['title'][:50]})")                 if target else ("new", "new pattern for the battery")
        if status == "new" and kind == "lesson":
            near = similar_entry(f"{best['title']} {best['text']}", memory)
            if near:
                relation = f"similar to {near['id']} ({near['title'][:60]}): check whether it adds anything"
        reflection = best["code"].startswith("reflection:")
        repo_run = best["code"].startswith(("repository:", "battery:"))
        stages = _list(meta.get("stages")) or [_STAGE_OF_CODE.get(best["code"].split(":")[0], str(meta.get("stage")))]
        out.append({
            "id": _cid(key), "key": key, "kind": kind, "status": status, "relation": relation,
            "title": best["title"], "confidence": best["confidence"], "skill": meta.get("skill") or "",
            "stages": stages, "code": best["code"], "text": text, "features": _features(items),
            "strategy": meta.get("strategy") or "", "result": meta.get("result") or "",
            "runs": [(i["run"], i["task"]) for i in items], "pending_runs": [i["run"] for i in new_items],
            "lessons": [i["lesson"] for i in items],
            "evidence": [{"run": i["run"], "task": i["task"], "confidence": i["confidence"],
                          "lines": i["evidence"][:4]} for i in new_items],
            "specific": _specific_names(text) if kind == "lesson" else [],
            "hint": ("This is the agent's own wording for one bug: generalise it before adding."
                     if best["code"].startswith("skill-feedback") and not known else
                     "Written by a model from this run's records after the run. The framework graded it from the "
                     "facts it cites; read the evidence before adding it." if reflection and not known else ""),
            "kind_label": "test pattern for the battery (knowledge/battery.md)" if kind == "battery" else
                          "lesson from a whole-repository run" if repo_run else ("model reflection" + (f" ({meta.get('reflection')})" if meta.get("reflection") else "")
                           if reflection else "skill correction" if best["code"].startswith("skill-feedback")
                           else {"strategy": "strategy result", "lesson": "lesson"}[kind]),
        })
    order = {"contradicts": 0, "new": 1, "known": 2}
    out.sort(key=lambda c: (order[c["status"]], RANK.get(c["confidence"], 1), -len(c["runs"]), c["title"]))
    return out


# -- decisions -> layer 2: the experience file -------------------------------------------------------------

def _render(e: dict[str, Any]) -> str:
    f = e.get("features") or {}
    meta = [("kind", e["kind"]), ("stage", ", ".join(e.get("stages") or [])), ("skill", e.get("skill")),
            ("confidence", e.get("confidence")), ("strategy", e.get("strategy")), ("result", e.get("result")),
            ("frameworks", ", ".join(f.get("frameworks") or [])), ("trigger", f.get("trigger")),
            ("timing", f.get("timing")),
            ("seen in", ", ".join(f"{r} ({t})" for r, t in e.get("runs") or [])),
            ("key", e.get("key")), ("added", e.get("added")), ("updated", e.get("updated"))]
    lines = [f"## {e['id']}: {e['title']}", "", e.get("text", "").strip(), ""]
    lines += [f"- {k}: {v}" for k, v in meta if v]
    return "\n".join(lines) + "\n"


def _blocks(text: str) -> tuple[str, list[tuple[str, str]]]:
    """(preamble, [(entry id, block text)]) of the experience file, preserving hand-written text."""
    parts = re.split(r"(?m)^(?=## )", text)
    pre, blocks = (parts[0] if parts and not parts[0].startswith("## ") else ""), []
    for p in parts:
        if p.startswith("## "):
            m = re.match(r"## +([A-Za-z0-9_.\-]+)", p)
            blocks.append((m.group(1) if m else "", p if p.endswith("\n") else p + "\n"))
    return pre, blocks


def _write(pre: str, blocks: list[tuple[str, str]]) -> None:
    text = (pre.rstrip() + "\n\n" if pre.strip() else HEADER + "\n") + "\n".join(b.rstrip() + "\n" for _, b in blocks)
    experience_file().write_text(text, encoding="utf-8")


def decide(cid: str, decision: str, text: str | None = None, note: str = "") -> dict[str, Any]:
    """Add a candidate to the experience (or merge it into the known entry), or reject it."""
    if decision not in ("add", "reject"):
        raise ValueError("decision must be add or reject")
    cand = next((c for c in pending() if c["id"] == cid), None)
    if cand is None:
        raise ValueError(f"no pending candidate {cid} (see `asr review --list`)")
    state = _state()
    today = date.today().isoformat()
    result: dict[str, Any] = {"candidate": cid, "decision": decision}
    if decision == "add" and cand["kind"] == "battery":
        from asr.skills.battery import add_or_update
        if text is not None and not text.strip():
            raise ValueError("the pattern text must not be empty")
        pid, updated = add_or_update(cand["code"], cand["title"], text or cand["text"], cand["pending_runs"])
        result.update(entry=pid, merged=updated, file="battery")
    elif decision == "add":
        if text is not None and not text.strip():
            raise ValueError("the experience text must not be empty")
        f = experience_file()
        pre, blocks = _blocks(f.read_text(encoding="utf-8")) if f.exists() else ("", [])
        memory = {e["id"]: e for e in parse_experience("".join(b for _, b in blocks))}
        known = next((e for e in memory.values() if e["key"] == cand["key"]), None)
        if known:
            runs = list(zip(known["runs"], known["tasks"]))
            runs += [rt for rt in cand["runs"] if rt[0] not in known["runs"]]
            conf = min((known["confidence"], cand["confidence"]), key=lambda c: RANK.get(c, 1))
            entry = {**known, "runs": runs, "confidence": conf, "updated": today, "text": text or known["text"],
                     "stages": known["stages"] or cand["stages"]}
            blocks = [(i, _render(entry) if i == known["id"] else b) for i, b in blocks]
        else:
            nums = [int(m.group(1)) for i in memory for m in [re.fullmatch(r"E(\d+)", i)] if m]
            entry = {"id": f"E{max(nums, default=0) + 1}", "title": _entry_title(cand), "text": text or cand["text"],
                     "kind": cand["kind"], "stages": cand["stages"], "skill": cand["skill"],
                     "confidence": cand["confidence"], "strategy": cand["strategy"], "result": cand["result"],
                     "features": cand["features"], "runs": cand["runs"], "key": cand["key"], "added": today}
            blocks.append((entry["id"], _render(entry)))
        _write(pre, blocks)
        result.update(entry=entry["id"], merged=bool(known))
    for run in cand["pending_runs"]:
        state["decisions"].setdefault(cand["key"], {})[run] = {
            "decision": "added" if decision == "add" else "rejected", "at": now_iso(), "note": note,
            **({"entry": result["entry"]} if decision == "add" else {})}
    _save(state)
    return result


def _entry_title(c: dict[str, Any]) -> str:
    if c["kind"] == "strategy":
        kind = " ".join(x for x in (c["features"].get("trigger"), "bug") if x)
        timing = f" ({c['features']['timing']})" if c["features"].get("timing") else ""
        return f"`{c['strategy']}` on a {kind}{timing}: {c['result']}"
    return c["title"]


# -- layer 3: pointers to skill changes ----------------------------------------------------------------------

def skill_candidates(min_runs: int = 2, min_tasks: int = 2) -> list[dict[str, Any]]:
    """Experience entries about a skill with enough evidence for a proposal (never applied automatically).

    Several runs of ONE task are not evidence that a skill change generalises, so at least ``min_tasks``
    different tasks are required."""
    if not experience_file().exists():
        return []
    open_lessons: dict[str, list[str]] = {}
    for meta, path in _existing_lessons():
        if meta.get("status") == "open" and meta.get("confidence") != "hypothesis":
            code = lesson_code(meta, split_frontmatter(path.read_text(encoding="utf-8"))[1])
            open_lessons.setdefault(_key(meta, code), []).append(str(meta.get("id")))
    out = []
    for e in parse_experience(experience_file().read_text(encoding="utf-8")):
        if e["kind"] != "lesson" or not e["skill"] or e["confidence"] == "hypothesis":
            continue
        if len(set(e["runs"])) < min_runs or len(set(e["tasks"])) < min_tasks:
            continue
        lessons = open_lessons.get(e["key"], [])
        out.append({"entry": e["id"], "title": e["title"], "skill": e["skill"], "runs": len(set(e["runs"])),
                    "tasks": len(set(e["tasks"])), "confidence": e["confidence"], "lessons": lessons,
                    "command": ("asr skills propose " + " ".join(f"--lesson {l}" for l in lessons)) if lessons else ""})
    return out


def experience_summary() -> dict[str, Any]:
    f = experience_file()
    text = f.read_text(encoding="utf-8") if f.exists() else ""
    return {"path": str(f), "id": experience_id(text) if text else None, "entries": parse_experience(text),
            "text": text}


# -- human-readable rendering (CLI) --------------------------------------------------------------------------

STATUS_LABEL = {"new": "NEW", "known": "ALREADY KNOWN", "contradicts": "CONTRADICTS THE EXPERIENCE"}
CONF_LABEL = {"confirmed": "confirmed by the hidden evaluation", "observed": "observed in the run records",
              "hypothesis": "unconfirmed (the agent's claim or an inferred cause)"}


def render_candidate(c: dict[str, Any], n: int | None = None, total: int | None = None) -> list[str]:
    head = f"[{n}/{total}] " if n else ""
    runs = ", ".join(f"{r} ({t})" for r, t in c["runs"])
    L = [f"{head}{c['id']}  {STATUS_LABEL[c['status']]}" + (f" - {c['relation']}" if c["relation"] else ""),
         f"  What was found : {c['title']}",
         f"  Kind           : {c['kind_label']}" + (f", skill {c['skill']}" if c["skill"] else ""),
         f"  Certainty      : {CONF_LABEL.get(c['confidence'], c['confidence'])}",
         f"  Seen in        : {runs}",
         "  Evidence (new runs):"]
    for ev in c["evidence"]:
        L.append(f"    - {ev['run']} ({ev['task']}), {ev['confidence']}:")
        L += [f"        {line[:220]}" for line in ev["lines"]]
    L.append("  Text for the battery (what the agent will read):" if c["kind"] == "battery"
             else "  Text for the experience (what the agent will read):")
    L += [f"    {line}" for line in _wrap(c["text"])]
    if c.get("hint"):
        L.append(f"  ! {c['hint']}")
    if c["specific"]:
        L.append(f"  ! contains project-specific names ({', '.join(c['specific'])}): edit to generalise before adding")
    return L


def _wrap(text: str, width: int = 96) -> list[str]:
    out = []
    code = False
    for para in (text or "(no text)").splitlines():
        if para.lstrip().startswith("```"):
            code = not code
            out.append(para)
            continue
        if code:                         # code keeps its indentation
            out.append(para)
            continue
        line = ""
        for w in para.split():
            if len(line) + len(w) + 1 > width:
                out.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        out.append(line)
    return out
