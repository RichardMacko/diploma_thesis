"""Experience from earlier experiments as guidance for this run (adaptivity level A, informed by C).

Experience is ONE human-readable file, ``knowledge/experience.md``. Every entry in it was approved by
a human in ``asr review`` (``asr.skills.review``) or written by hand; nothing enters it automatically.
It holds only agent-safe content - generalised guidance, confidence, the runs and tasks an entry
comes from, coarse bug features and strategy outcome categories - never raw evidence, file names of
reference fixes or test code.

Each run reads the current file, records its content id (``X-<hash>``) and keeps a copy of it in the
run directory and in ``knowledge/experience/versions/``, so a run stays reproducible and an
assessment can pin one version for both arms. (Older runs used JSON snapshots ``E-*.json``; those
ids still resolve.) This module turns the experience into

* **guidance** for a stage's prompt: the few lessons most relevant to this repository/bug/stage,
  each labelled with its confidence. Hypotheses are presented as something to check, never as fact;
* a bounded **prior** for strategy selection (at most +/- ``MAX_PRIOR`` on a rule score of 0-5), so
  the rule ranking and the model's own judgement still decide, and an untried or demoted strategy
  stays available (exploration).

Lessons and outcomes that come from the *current task* are skipped: for a development task they
would carry knowledge of its own hidden evaluation into the run. Every use is recorded
(``ExperienceLog``) so a report can say which lessons influenced which decision.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from asr.paths import layout

SNAPSHOT_VERSION = 1
CONFIDENCE_WEIGHT = {"confirmed": 3.0, "observed": 2.0, "hypothesis": 1.0}
MAX_GUIDANCE_CHARS = 24_000  # all eligible entries are shown; only beyond this budget are the least similar left out
MAX_PRIOR = 2.0             # bound of the strategy prior (rule scores range 0..5)
OUTCOME_VALUE = {           # strategy outcome category -> value (sign = good/bad for the strategy)
    "valid-reproduction": 1.0,      # hidden evaluation: fails on buggy, passes on fixed
    "invalid-test": -1.0,           # hidden evaluation: also fails on the fix
    "missed-bug": -1.0,             # hidden evaluation: passes on buggy
    "reproduced-unverified": 0.5,   # agent-side only: a test was accepted
    "not-triggered": -0.5,          # agent-side only: every test passed on the buggy code
}

GUIDANCE_NOTE = ("Lessons from earlier experiments on other tasks, approved by a person. They are evidence, not "
                 "rules. Decide yourself which of them fit THIS bug and this step: apply those, ignore the others. "
                 "confirmed = verified by an independent hidden evaluation; observed = a recorded fact whose cause "
                 "is not established; hypothesis = an unverified suspicion - something to check, never a fact.")
USE_NOTE = ("Report your decision: add the key \"experience_used\" to your JSON answer (if your answer is not a "
            "JSON object, put it in a separate ```json block before the rest):\n"
            "{\"experience_used\": [{\"id\": \"<entry id>\", \"how\": \"<what you did because of it>\"}], "
            "\"experience_ignored\": [{\"id\": \"<entry id>\", \"why\": \"<why it does not fit here>\"}]}")


def experience_dir() -> Path:
    return layout().knowledge / "experience"


def experience_file() -> Path:
    return layout().knowledge / "experience.md"


# -- the experience file ----------------------------------------------------------------------------------------
#
#   ## E3: <title>
#   <guidance text shown to the agent; any number of lines>
#
#   - kind: lesson | strategy
#   - stage: strategy, test-generation
#   - skill: deterministic-interruption-injection
#   - confidence: confirmed | observed | hypothesis
#   - frameworks: anyio
#   - trigger: cancellation
#   - timing: during-cleanup
#   - strategy: pre-cancelled-scope          (kind strategy)
#   - result: valid-reproduction             (kind strategy)
#   - seen in: run-a (task-x), run-b (task-y)
#   - key: <grouping key used by asr review>
#   - added: 2026-12-08

META_KEYS = ("kind", "stage", "skill", "confidence", "frameworks", "resources", "trigger", "timing", "strategy",
             "result", "seen in", "key", "added", "updated")
_META = re.compile(r"^- (" + "|".join(re.escape(k) for k in META_KEYS) + r"):\s*(.*)$")
_SEEN = re.compile(r"([A-Za-z0-9_.\-]+)\s*\(([A-Za-z0-9_.\-]+)\)")
_HEAD = re.compile(r"^## +([A-Za-z0-9_.\-]+)\s*[:.\-\u2013]?\s*(.*)$")


def parse_experience(text: str) -> list[dict[str, Any]]:
    """Entries of the experience file: id, title, text (guidance) and metadata."""
    entries, cur = [], None
    for line in text.splitlines():
        h = _HEAD.match(line)
        if h:
            cur = {"id": h.group(1), "title": h.group(2).strip(), "meta": {}, "lines": []}
            entries.append(cur)
            continue
        if cur is None:
            continue
        m = _META.match(line.strip())
        if m:
            cur["meta"][m.group(1)] = m.group(2).strip()
        else:
            cur["lines"].append(line)
    out = []
    for e in entries:
        m = e["meta"]
        seen = _SEEN.findall(m.get("seen in", ""))
        split = lambda k: [x.strip() for x in m.get(k, "").split(",") if x.strip()]  # noqa: E731
        out.append({"id": e["id"], "title": e["title"], "text": "\n".join(e["lines"]).strip(),
                    "kind": m.get("kind") or "lesson", "stages": split("stage"), "skill": m.get("skill") or "",
                    "confidence": m.get("confidence") or "observed", "strategy": m.get("strategy") or "",
                    "result": m.get("result") or "", "runs": [r for r, _ in seen], "tasks": [t for _, t in seen],
                    "features": {"frameworks": split("frameworks"), "resources": split("resources"),
                                 "trigger": m.get("trigger") or "", "timing": m.get("timing") or ""},
                    "key": m.get("key") or "", "added": m.get("added") or "", "updated": m.get("updated") or ""})
    return out


def experience_id(text: str) -> str:
    return "X-" + hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:10]


def snapshot_from_text(text: str) -> dict[str, Any] | None:
    """The experience file as the structure ``Experience`` consumes; None if it has no entries."""
    entries = parse_experience(text)
    if not entries:
        return None
    lessons, strategies = [], []
    for e in entries:
        if e["kind"] == "strategy":
            for run, task in zip(e["runs"], e["tasks"]):
                strategies.append({"entry": e["id"], "run": run, "task": task, "strategy": e["strategy"],
                                   "result": e["result"], "confidence": e["confidence"], "features": e["features"]})
        elif e["text"]:
            lessons.append({"id": e["id"], "code": e["key"] or e["id"], "stages": e["stages"], "skill": e["skill"],
                            "confidence": e["confidence"], "guidance": e["text"], "runs": e["runs"],
                            "tasks": e["tasks"], "features": e["features"], "title": e["title"]})
    return {"version": SNAPSHOT_VERSION, "id": experience_id(text), "source": "experience.md",
            "lessons": lessons, "strategies": strategies, "text": text}


def freeze(snapshot: dict[str, Any], run_dir: Path | None = None) -> None:
    """Keep the exact experience a run read: in the run directory and as a version for later pinning."""
    text = snapshot.get("text")
    if not text:
        return
    versions = experience_dir() / "versions"
    versions.mkdir(parents=True, exist_ok=True)
    v = versions / f"{snapshot['id']}.md"
    if not v.exists():
        v.write_text(text, encoding="utf-8")
    if run_dir is not None:
        (run_dir / "experience.md").write_text(text, encoding="utf-8")


def _created(p: Path) -> str:
    try:
        return str(json.loads(p.read_text(encoding="utf-8")).get("created") or "")
    except (OSError, ValueError):
        return ""


def resolve_snapshot(mode: str | None) -> dict[str, Any] | None:
    """``off``/None -> no experience; ``latest``/``on`` -> the current experience file (None while it has
    no entries); ``X-...`` -> a version a run or assessment recorded; ``E-...`` -> a legacy JSON snapshot."""
    if not mode or mode == "off":
        return None
    d = experience_dir()
    if mode in ("latest", "on", "current"):
        f = experience_file()
        return snapshot_from_text(f.read_text(encoding="utf-8")) if f.exists() else None
    if mode.startswith("X-"):
        p = d / "versions" / f"{mode}.md"
        if not p.exists():
            raise FileNotFoundError(f"experience version {mode} not found in {p.parent}")
        return snapshot_from_text(p.read_text(encoding="utf-8"))
    if mode == "latest-json":                       # legacy: newest JSON snapshot
        # ids are date + content hash, so their names do not sort by age: use the recorded creation time
        files = sorted(d.glob("E-*.json"), key=lambda f: (_created(f), f.stat().st_mtime))
        if not files:
            return None
        p = files[-1]
    else:
        p = d / f"{mode}.json"
        if not p.exists():
            raise FileNotFoundError(f"experience snapshot {mode} not found in {d}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if data.get("version") != SNAPSHOT_VERSION:
        raise ValueError(f"experience snapshot {p.name} has format version {data.get('version')}, "
                         f"expected {SNAPSHOT_VERSION}")
    return data


def _features_of(features: dict[str, Any], analysis: dict[str, Any] | None) -> dict[str, Any]:
    analysis = analysis or {}
    return {"frameworks": {str(x).lower() for x in features.get("frameworks", set())},
            "trigger": str(analysis.get("trigger") or next(iter(sorted(features.get("interruption_types", set()))), "")).lower(),
            "timing": str(analysis.get("timing") or "").lower(),
            "resources": {str(x).lower() for x in features.get("resources", set())}}


def similarity(entry_features: dict[str, Any], current: dict[str, Any]) -> tuple[float, list[str]]:
    """Feature overlap between an experience entry and the current bug (0 .. 2.5) with reasons."""
    ef = entry_features or {}
    score, why = 0.0, []
    fw = {str(x).lower() for x in ef.get("frameworks") or []} & current["frameworks"]
    if fw:
        score += 1.0
        why.append(f"same framework ({', '.join(sorted(fw))})")
    if ef.get("trigger") and str(ef["trigger"]).lower() == current["trigger"]:
        score += 1.0
        why.append(f"same trigger ({current['trigger']})")
    if ef.get("timing") and str(ef["timing"]).lower() == current["timing"]:
        score += 0.5
        why.append(f"same timing ({current['timing']})")
    res = {str(x).lower() for x in ef.get("resources") or []} & current["resources"]
    if res:
        score += 0.5
        why.append(f"same resource ({', '.join(sorted(res))})")
    return min(score, 2.5), why


@dataclass
class Experience:
    snapshot: dict[str, Any]
    task_id: str
    used: dict[str, list[dict[str, Any]]] = field(default_factory=dict)          # shown, per stage
    omitted: dict[str, list[dict[str, Any]]] = field(default_factory=dict)       # eligible but not shown
    model_use: dict[str, dict[str, Any]] = field(default_factory=dict)           # per model call: used / ignored

    @property
    def id(self) -> str:
        return self.snapshot.get("id", "?")

    def _foreign(self, tasks: list[str]) -> list[str]:
        return [t for t in tasks or [] if t != self.task_id]

    def guidance(self, stage: str, features: dict[str, Any], analysis: dict[str, Any] | None = None,
                 budget: int = MAX_GUIDANCE_CHARS) -> list[dict[str, Any]]:
        """Every approved lesson that may be shown for ``stage``. The framework applies only the rules of a
        valid experiment (the stage, never evidence from this very task); which lessons fit the bug is
        decided by the model, which reports it (``experience_used``). ``relevance`` (feature similarity)
        only orders the list and decides what is left out if the entries exceed ``budget`` characters."""
        cur = _features_of(features, analysis)
        out = []
        for e in self.snapshot.get("lessons", []):
            stages = e.get("stages") or [e.get("stage")]
            if stage not in stages or not e.get("guidance"):
                continue
            runs = [r for r, t in zip(e.get("runs") or [], e.get("tasks") or []) if t != self.task_id]
            if not runs:            # only evidence from this very task: never fed back into it
                continue
            sim, why = similarity(e.get("features") or {}, cur)
            rel = CONFIDENCE_WEIGHT.get(e.get("confidence"), 1.0) + min(len(runs), 3) * 0.5 - 0.5 + sim
            out.append({"id": e["id"], "title": e.get("title"), "code": e.get("code"), "skill": e.get("skill"), "confidence": e.get("confidence"),
                        "runs": len(runs), "relevance": round(rel, 2), "why": why or ["same stage"],
                        "guidance": e["guidance"]})
        out.sort(key=lambda g: (-g["relevance"], _id_number(g["id"])))
        kept, used = [], 0
        for g in out:
            size = len(g["guidance"]) + len(g.get("title") or "") + 80
            if used + size > budget and kept:
                self.omitted.setdefault(stage, []).append({"id": g["id"], "reason": "experience budget exceeded"})
                continue
            kept.append(g)
            used += size
        return kept

    def prompt_block(self, items: list[dict[str, Any]]) -> str:
        if not items:
            return ""
        lines = []
        for g in items:
            text = g["guidance"].strip().replace("\n", " ")
            if g["confidence"] == "hypothesis":
                text = "Check whether this applies (unconfirmed): " + text
            lines.append(f"- [{g['id']}; {g['confidence']}; seen in {g['runs']} run(s)"
                         f"{'; ' + g['skill'] if g.get('skill') else ''}] {g.get('title') or ''}: {text}")
        return (f"<experience version=\"{self.id}\">\n{GUIDANCE_NOTE}\n\n" + "\n".join(lines)
                + f"\n\n{USE_NOTE}\n</experience>")

    def note_use(self, purpose: str, reply: str, shown: list[str]) -> dict[str, Any] | None:
        """Record which of the shown entries the model says it used or ignored (its claim, kept with the run)."""
        found = _use_report(reply)
        if found is None:
            self.model_use[purpose] = {"reported": False, "shown": shown}
            return None
        used = [u for u in found["used"] if u["id"] in shown]
        ignored = [u for u in found["ignored"] if u["id"] in shown]
        silent = [i for i in shown if i not in {u["id"] for u in used + ignored}]
        self.model_use[purpose] = {"reported": True, "shown": shown, "used": used, "ignored": ignored,
                                   "not_mentioned": silent,
                                   "unknown_ids": [u["id"] for u in found["used"] + found["ignored"] if u["id"] not in shown]}
        return self.model_use[purpose]

    def strategy_prior(self, names: list[str], features: dict[str, Any],
                       analysis: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
        """Bounded score adjustment per strategy from the outcomes of earlier runs on other tasks."""
        cur = _features_of(features, analysis)
        out: dict[str, dict[str, Any]] = {}
        for name in names:
            total, evidence, counts = 0.0, [], {}
            for o in self.snapshot.get("strategies", []):
                if o.get("strategy") != name or o.get("task") == self.task_id:
                    continue
                value = OUTCOME_VALUE.get(o.get("result"), 0.0)
                if not value:
                    continue
                sim, _ = similarity(o.get("features") or {}, cur)
                weight = 0.5 + sim / 2.5          # 0.5 (unrelated bug) .. 1.5 (same framework/trigger/timing)
                total += value * weight
                counts[o["result"]] = counts.get(o["result"], 0) + 1
                evidence.append(o.get("run"))
            if not evidence:
                continue
            adj = max(-MAX_PRIOR, min(MAX_PRIOR, round(total * 2) / 2))
            summary = ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))
            out[name] = {"adjustment": adj, "summary": summary, "runs": evidence}
        return out

    def record(self, stage: str, entries: list[dict[str, Any]]) -> None:
        self.used.setdefault(stage, []).extend(entries)

    def to_dict(self) -> dict[str, Any]:
        return {"snapshot": self.id, "created": self.snapshot.get("created"), "used": self.used,
                "omitted": self.omitted, "model_use": self.model_use}


def _id_number(eid: str) -> tuple[int, str]:
    m = re.search(r"(\d+)$", str(eid))
    return (int(m.group(1)) if m else 10**9, str(eid))


def _use_report(reply: str) -> dict[str, list[dict[str, str]]] | None:
    """``experience_used`` / ``experience_ignored`` from any JSON object in the reply, or None."""
    for m in re.finditer(r"```(?:json)?[ \t]*\n(.*?)\n```", reply or "", re.S):
        try:
            obj = json.loads(m.group(1))
        except ValueError:
            continue
        if isinstance(obj, dict) and ("experience_used" in obj or "experience_ignored" in obj):
            def items(key: str, text: str) -> list[dict[str, str]]:
                raw = obj.get(key) or []
                return [{"id": str(i.get("id", "")).strip(), text: str(i.get(text) or i.get("how") or i.get("why") or "")}
                        for i in raw if isinstance(i, dict) and i.get("id")] if isinstance(raw, list) else []
            return {"used": items("experience_used", "how"), "ignored": items("experience_ignored", "why")}
    return None


def load_experience(mode: str | None, task_id: str) -> Experience | None:
    snap = resolve_snapshot(mode)
    return Experience(snap, task_id) if snap else None
