"""Minimal YAML-subset frontmatter parser (no PyYAML dependency).

Supports ``key: scalar``, ``key: [a, b]``, block lists (``- item``) and one level of nested
mappings, which is all SKILL.md frontmatter needs.
"""
from __future__ import annotations

from typing import Any


def _scalar(v: str) -> Any:
    v = v.strip()
    if not v:
        return ""
    if v[0] in "\"'" and v[-1] == v[0]:
        return v[1:-1]
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        return [_scalar(x) for x in _split_list(inner)] if inner else []
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v) if v.count(".") == 1 and v.replace(".", "").isdigit() else v
    except ValueError:
        return v


def _split_list(s: str) -> list[str]:
    out, cur, q = [], "", None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
            cur += ch
        elif ch == ",":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur)
    return out


def parse_block(lines: list[str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        key, _, rest = line.partition(":")
        key = key.strip()
        rest = rest.strip()
        if rest:
            result[key] = _scalar(rest)
            i += 1
            continue
        # nested block
        block = []
        i += 1
        while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
            if lines[i].strip():
                block.append(lines[i])
            i += 1
        if block and block[0].strip().startswith("- "):
            result[key] = [_scalar(b.strip()[2:]) for b in block if b.strip().startswith("- ")]
        elif block:
            indent = len(block[0]) - len(block[0].lstrip())
            result[key] = parse_block([b[indent:] for b in block])
        else:
            result[key] = None
    return result


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return {}, text
    return parse_block(lines[1:end]), "\n".join(lines[end + 1:]).lstrip("\n")
