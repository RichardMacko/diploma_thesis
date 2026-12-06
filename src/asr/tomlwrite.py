"""Minimal TOML writer for the framework's own files (task.toml, oracle.toml, repo registry).

The standard library reads TOML (``tomllib``) but cannot write it. Supported values: str, int,
float, bool, lists of scalars, and dicts - a dict at the top level becomes a ``[table]``, a dict
inside a table becomes an inline table. Multi-line strings are written as readable ``\"\"\"`` blocks.
Every file written here is parsed back with ``tomllib`` before it is returned (round-trip check).
"""
from __future__ import annotations

import json
import tomllib
from typing import Any


def _string(s: str) -> str:
    if "\n" in s:
        body = s.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
        # a trailing "line-ending backslash" lets the closing quotes sit on their own line
        # without adding a newline to the value
        return '"""\n' + body + "\\\n" + '"""'
    return json.dumps(s, ensure_ascii=False)  # JSON escapes are valid TOML basic-string escapes


def _value(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return _string(v)
    if isinstance(v, (list, tuple)):
        items = [_value(x) for x in v]
        one_line = "[" + ", ".join(items) + "]"
        if len(one_line) <= 100:
            return one_line
        return "[\n" + "".join(f"    {i},\n" for i in items) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{_key(k)} = {_value(x)}" for k, x in v.items()) + " }"
    raise TypeError(f"cannot write {type(v).__name__} to TOML")


def _key(k: str) -> str:
    return k if k.replace("_", "").replace("-", "").isalnum() else json.dumps(k)


def dumps(data: dict[str, Any], header: str = "") -> str:
    lines = [f"# {l}" if l else "#" for l in header.splitlines()]
    tables = []
    for k, v in data.items():
        if v is None:
            continue
        if isinstance(v, dict):
            tables.append((k, v))
        else:
            lines.append(f"{_key(k)} = {_value(v)}")
    for name, table in tables:
        lines += ["", f"[{_key(name)}]"]
        lines += [f"{_key(k)} = {_value(v)}" for k, v in table.items() if v is not None]
    text = "\n".join(lines) + "\n"
    tomllib.loads(text)  # round-trip check: never write a file the framework cannot read back
    return text
