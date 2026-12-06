"""Robust extraction of structured content from model output."""
from __future__ import annotations

import json
import re
from typing import Any

_FENCE = re.compile(r"```([A-Za-z0-9_+-]*)[ \t]*\n(.*?)\n```", re.S)


def code_blocks(text: str, lang: str | None = None) -> list[str]:
    out = []
    for m in _FENCE.finditer(text or ""):
        if lang is None or m.group(1).lower() in (lang, ""):
            out.append(m.group(2))
    return out


def extract_code(text: str, lang: str = "python") -> str:
    blocks = code_blocks(text, lang)
    if blocks:
        return max(blocks, key=len)
    raise ValueError("no fenced code block in model output")


def extract_json(text: str) -> Any:
    for block in code_blocks(text, "json"):
        try:
            return json.loads(block)
        except json.JSONDecodeError:
            continue
    # first balanced {...} or [...]
    s = text or ""
    for opener, closer in (("{", "}"), ("[", "]")):
        start = s.find(opener)
        while start != -1:
            depth, in_str, esc = 0, False, False
            for i in range(start, len(s)):
                ch = s[i]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                elif ch == '"':
                    in_str = True
                elif ch == opener:
                    depth += 1
                elif ch == closer:
                    depth -= 1
                    if depth == 0:
                        try:
                            return json.loads(s[start:i + 1])
                        except json.JSONDecodeError:
                            break
            start = s.find(opener, start + 1)
    raise ValueError("no JSON object in model output")


class EditError(Exception):
    pass


def apply_edits(files: dict[str, str], edits: list[dict[str, str]]) -> dict[str, str]:
    """Apply search/replace edits. Each ``search`` must occur exactly once in its file."""
    out = dict(files)
    for i, e in enumerate(edits, 1):
        path, search, replace = e.get("file"), e.get("search"), e.get("replace")
        if not path or search is None or replace is None:
            raise EditError(f"edit {i}: needs file, search and replace")
        if path not in out:
            raise EditError(f"edit {i}: unknown file {path}")
        n = out[path].count(search)
        if n != 1:
            raise EditError(f"edit {i}: search text occurs {n} times in {path} (must be exactly once)")
        out[path] = out[path].replace(search, replace, 1)
    return out
