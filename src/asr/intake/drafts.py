"""Draft files of an intake task.

Single source of truth: ``intake/tasks/<id>/intake.json`` (curator side, versioned). The files
``tasks/<id>/task.toml`` (agent-visible) and ``oracle/<id>/oracle.toml`` (hidden) are *rendered*
from it. Hand edits of the description, hints and split in the draft ``task.toml`` are synced
back into the record before review and approval (:func:`sync_from_task_file`).
"""
from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from asr.intake.mining import is_test_module
from asr.paths import layout
from asr.tomlwrite import dumps
from asr.util import git, read_json, write_json
from asr.workspace.mirror import Mirror


def task_dir(task_id: str) -> Path:
    return layout().tasks / task_id


def oracle_dir(task_id: str) -> Path:
    return layout().oracle / task_id


def record_dir(task_id: str) -> Path:
    return layout().intake / "tasks" / task_id


def load_record(task_id: str) -> dict[str, Any]:
    rec = read_json(record_dir(task_id) / "intake.json")
    if not rec:
        raise FileNotFoundError(f"{task_id} is not an intake task (no intake/tasks/{task_id}/intake.json)")
    return rec


def save_record(rec: dict[str, Any]) -> Path:
    return write_json(record_dir(rec["id"]) / "intake.json", rec)


# --- source hints and reference tests --------------------------------------------------------------
def tree_files(mirror: Mirror, rev: str) -> list[str]:
    out = git("-c", "core.quotepath=false", "--git-dir", str(mirror.path), "ls-tree", "-r", "--name-only", rev)
    return [l for l in out.splitlines() if l.strip()]


def resolve_issue_hints(mirror: Mirror, rev: str, text: str, explicit: list[str], files: list[str]) -> dict[str, Any]:
    """hints_policy=issue: files named in the bug report, or defining identifiers it mentions."""
    import ast
    import re

    from asr.agent.analysis import identifiers_in  # pure text helper, no oracle access
    from asr.intake.mining import is_source_file
    present = set(files)
    hints, why = [], {}
    for h in explicit:
        if h in present:
            hints.append(h)
            why[h] = "given explicitly"
    for path in re.findall(r"[\w./-]+\.py\b", text):
        if path in present and path not in hints:
            hints.append(path)
            why[path] = "path named in the bug report"
    idents = identifiers_in(text)
    if idents:
        wanted = {p for i in idents for p in i.split(".")}
        score: dict[str, int] = {}
        for f in (f for f in files if is_source_file(f)):
            src = git("--git-dir", str(mirror.path), "show", f"{rev}:{f}", check=False)
            try:
                tree = ast.parse(src)
            except SyntaxError:
                continue
            names = {n.name for n in ast.walk(tree) if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                     and n.col_offset == 0}
            hit = names & wanted
            if hit:
                score[f] = len(hit)
                why.setdefault(f, f"defines {', '.join(sorted(hit))} (mentioned in the bug report)")
        for f in sorted(score, key=lambda f: (-score[f], f))[:3]:
            if f not in hints:
                hints.append(f)
    return {"source_hints": hints, "reasons": {h: why[h] for h in hints}}


def reference_tests(files: list[str], hints: list[str], policy: str, fix_modified_tests: list[str]) -> dict[str, Any]:
    """Regression tests and style reference. They reach the agent's prompts, so with policy
    ``issue``/``none`` they are derived from the hints only (never from the fix)."""
    if policy == "oracle-files":
        reg = [t for t in fix_modified_tests if t in set(files) and is_test_module(t)]
        return {"regression": reg, "style_reference": reg[0] if reg else None,
                "origin": "test modules modified by the fix (policy oracle-files)"}
    tests = [f for f in files if is_test_module(f)]
    reg = []
    for h in hints:
        stem = h.rsplit("/", 1)[-1].removesuffix(".py").lstrip("_")
        for t in tests:
            name = t.rsplit("/", 1)[-1]
            if name in (f"test_{stem}.py", f"{stem}_test.py") and t not in reg:
                reg.append(t)
    return {"regression": reg, "style_reference": reg[0] if reg else None,
            "origin": "test modules named after the hinted source files" if reg else "none found"}


# --- rendering ---------------------------------------------------------------------------------------
def render_task(rec: dict[str, Any]) -> str:
    d = rec["decisions"]
    data = {
        "id": rec["id"], "project": rec["repo"]["project"], "status": rec["status"], "mode": rec["mode"],
        "split": d["split"],
        "repository": {"url": rec["repo"]["url"], "revision": rec["source"]["parent"]},
        "bug": {"title": d["title"], "report": d["report"], "source": d["bug_source"],
                "hints_policy": d["hints_policy"], "source_hints": d["source_hints"]},
        "environment": rec["repo"]["environment"],
        "tests": {"generated_test_path": rec["repo"].get("generated_test_path", "tests/test_asr_generated.py"),
                  "regression": d["regression"], "style_reference": d["style_reference"]},
    }
    header = ("Agent-visible task definition, generated by `asr intake`. Contains NO fix information.\n"
              "You may edit bug.title, bug.report, bug.source_hints and split while status = \"draft\";\n"
              f"then run: asr task review {rec['id']}")
    return dumps(data, header)


def render_oracle(rec: dict[str, Any]) -> str:
    v = rec["verification"]
    src = rec["source"]
    det = src.get("details", {})
    data = {
        "task": rec["id"], "buggy_revision": src["parent"], "fix_revision": src["ref"],
        "fix_reference": f"{det['github']}#{det['pr']}" if det.get("github") and det.get("pr") else "",
        "hidden_test_files": v["hidden_test_files"], "hidden_tests": v["hidden_tests"],
        "generated_by": "asr intake (historical mode)",
        "notes": (f"Verdict: {v['verdict']} - {v['reason']}\n"
                  f"Fix: {det.get('subject', '')}\n"
                  f"Full verification record: intake/tasks/{rec['id']}/intake.json"),
    }
    return dumps(data, "Hidden oracle (never shown to the agent). Generated by `asr intake`; derived by test transplantation.")


def write_files(rec: dict[str, Any]) -> None:
    save_record(rec)
    t = task_dir(rec["id"]) / "task.toml"
    t.parent.mkdir(parents=True, exist_ok=True)
    t.write_text(render_task(rec), encoding="utf-8", newline="\n")
    if rec["mode"] == "historical" and rec["verification"].get("hidden_tests"):
        o = oracle_dir(rec["id"]) / "oracle.toml"
        o.parent.mkdir(parents=True, exist_ok=True)
        o.write_text(render_oracle(rec), encoding="utf-8", newline="\n")


def sync_from_task_file(rec: dict[str, Any]) -> list[str]:
    """Take over hand edits of the editable fields from the draft task.toml. Returns changed fields."""
    p = task_dir(rec["id"]) / "task.toml"
    if not p.exists():
        return []
    data = tomllib.loads(p.read_text(encoding="utf-8"))
    bug, d, changed = data.get("bug", {}), rec["decisions"], []
    for key, value in (("title", bug.get("title")), ("report", (bug.get("report") or "").strip()),
                       ("source_hints", bug.get("source_hints")), ("split", data.get("split"))):
        if value is not None and value != d.get(key):
            d[key] = value
            changed.append(key)
    return changed
