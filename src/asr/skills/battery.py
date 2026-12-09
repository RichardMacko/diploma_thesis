"""The test-pattern battery (``knowledge/battery.md``): general, proven test patterns from which the model
builds concrete tests for any repository.

* The **text** of the battery is written by a person only: ``asr review`` adds or updates a pattern the
  model proposed (never automatically).
* The **record** of each pattern (used in how many runs, how many real bugs, how many false alarms) is a
  fact of the runs and is kept by the framework in ``knowledge/battery-record.json``.
* A run gets a snapshot: the text with the record line of every pattern, and records its version.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from asr.paths import layout

HEADER = """# Test-pattern battery

General interruption-safety test patterns. For every repository the model picks the patterns that fit
its components and builds concrete tests from them. `asr review` adds or updates patterns; you may also
edit them here by hand. Keep the text general: no project, class or file names.
"""
RESULTS = ("bug", "held", "false-alarm", "test-error")


def battery_file() -> Path:
    return layout().knowledge / "battery.md"


def record_file() -> Path:
    return layout().knowledge / "battery-record.json"


def blocks(text: str) -> tuple[str, list[tuple[str, str]]]:
    """(preamble, [(pattern id, block text)]); a block starts at a ``## P<n>:`` heading."""
    parts = re.split(r"(?m)^(?=## P\d+:)", text)
    pre = parts[0] if parts and not re.match(r"## P\d+:", parts[0]) else ""
    out = []
    for p in parts:
        m = re.match(r"## (P\d+):", p)
        if m:
            out.append((m.group(1), p if p.endswith("\n") else p + "\n"))
    return pre, out


def patterns() -> list[dict[str, str]]:
    f = battery_file()
    if not f.exists():
        return []
    out = []
    for pid, b in blocks(f.read_text(encoding="utf-8"))[1]:
        title = b.splitlines()[0].split(":", 1)[1].strip()
        key = next((l[7:].strip() for l in b.splitlines() if l.startswith("- key: ")), "")
        out.append({"id": pid, "title": title, "key": key, "text": b})
    return out


def load_record() -> dict[str, Any]:
    f = record_file()
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def record_line(r: dict[str, Any] | None) -> str:
    if not r or not r.get("runs"):
        return "- record: not used in any run yet"
    return (f"- record: used in {len(r['runs'])} run(s); found a real bug {r.get('bug', 0)}x, held "
            f"{r.get('held', 0)}x, false alarm {r.get('false-alarm', 0)}x, test error {r.get('test-error', 0)}x")


def snapshot() -> dict[str, Any] | None:
    """The battery as one run sees it: text plus the record line of every pattern; None while it is empty."""
    f = battery_file()
    if not f.exists():
        return None
    text = f.read_text(encoding="utf-8")
    pre, bl = blocks(text)
    if not bl:
        return None
    rec = load_record()
    shown = pre.rstrip() + "\n\n" + "\n".join(
        re.sub(r"(?m)^(- key: .*)$", lambda m: f"{record_line(rec.get(pid))}\n{m.group(1)}", b, count=1).rstrip() + "\n"
        for pid, b in bl)
    return {"id": "B-" + hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:10],
            "patterns": [pid for pid, _ in bl], "text": shown}


def update_record(run_id: str, used: list[dict[str, Any]]) -> list[str]:
    """Add one run's pattern use (facts) to the record; idempotent per run. Returns the patterns counted."""
    known = {p["id"] for p in patterns()}
    rec = load_record()
    counted = []
    for u in used:
        pid, result = str(u.get("pattern", "")), str(u.get("result", ""))
        if pid not in known or result not in RESULTS:
            continue
        r = rec.setdefault(pid, {"runs": []})
        if run_id in r["runs"]:
            continue
        r["runs"].append(run_id)
        r[result] = r.get(result, 0) + 1
        counted.append(pid)
    if counted:
        record_file().parent.mkdir(parents=True, exist_ok=True)
        record_file().write_text(json.dumps(rec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return counted


_META = ("- key: ", "- added: ", "- updated: ", "- source: ", "- record: ")


def merge(old_block: str, proposal: str) -> str:
    """An improvement of an existing pattern. The proposal's description replaces the old one when it
    brings one (it is a revision of the same text); a list line it brings (``- fits:``, ``- techniques:``,
    ...) replaces the old line with the same label; notes accumulate (duplicates dropped); its test
    skeleton replaces the old one when it brings one."""
    def split(text: str) -> tuple[list[str], list[str], str]:
        head, _, skel = text.partition("### Test skeleton")
        lines = [l for l in head.rstrip().splitlines() if l.strip() and not l.startswith(_META)]
        return ([l for l in lines if not l.startswith("- ")], [l for l in lines if l.startswith("- ")],
                skel.strip())

    def label(line: str) -> str:
        return line[2:].split(":", 1)[0].strip().lower() if ":" in line else line

    def same(a: str, b: str) -> bool:
        return " ".join(a.split()).rstrip(".") == " ".join(b.split()).rstrip(".")

    old_prose, old_items, old_skel = split("\n".join(old_block.splitlines()[1:]))   # without "## Pn:"
    new_prose, new_items, new_skel = split(proposal)
    items = list(old_items)
    for line in new_items:
        if any(same(line, x) for x in items):
            continue
        idx = next((i for i, x in enumerate(items) if label(x) == label(line)), None)
        if label(line) != "note" and idx is not None:
            items[idx] = line
        else:
            items.append(line)
    body = "\n".join(new_prose or old_prose).strip()
    body += ("\n\n" if body else "") + "\n".join(items)
    skel = new_skel or old_skel
    return body.strip() + (f"\n\n### Test skeleton\n\n{skel}" if skel else "")


def add_or_update(key: str, title: str, text: str, runs: list[str]) -> tuple[str, bool]:
    """Human decision from ``asr review``: write a pattern into the battery. Returns (pattern id, updated)."""
    f = battery_file()
    pre, bl = blocks(f.read_text(encoding="utf-8")) if f.exists() else (HEADER, [])
    known = next((p for p in patterns() if p["key"] == key), None)
    today = date.today().isoformat()
    body = text.strip()
    if known:
        old = known["text"]
        added = next((l for l in old.splitlines() if l.startswith("- added: ")), f"- added: {today}")
        src = next((l[10:] for l in old.splitlines() if l.startswith("- source: ")), "")
        src = ", ".join(x for x in [src, *runs] if x)
        # an improvement keeps the pattern's name: the proposal's title describes the change, not the pattern
        block = f"## {known['id']}: {known['title']}\n\n{body}\n\n- key: {key}\n{added}\n- updated: {today}\n- source: {src}\n"
        bl = [(i, block if i == known["id"] else b) for i, b in bl]
        pid, updated = known["id"], True
    else:
        nums = [int(i[1:]) for i, _ in bl]
        pid, updated = f"P{max(nums, default=0) + 1}", False
        bl.append((pid, f"## {pid}: {title}\n\n{body}\n\n- key: {key}\n- added: {today}\n- source: {', '.join(runs)}\n"))
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(pre.rstrip() + "\n\n" + "\n".join(b.rstrip() + "\n" for _, b in bl), encoding="utf-8")
    return pid, updated
