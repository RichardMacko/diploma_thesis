"""Map source lines to enclosing functions and find the functions a change touched."""
from __future__ import annotations

import ast
import difflib


def function_spans(source: str) -> list[tuple[str, int, int]]:
    """(qualname, first_line, last_line) for every function, innermost listed last."""
    tree = ast.parse(source)
    spans: list[tuple[str, int, int]] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = f"{prefix}{child.name}"
                first = min([child.lineno] + [d.lineno for d in child.decorator_list])
                spans.append((q, first, child.end_lineno or child.lineno))
                visit(child, q + ".")
            elif isinstance(child, ast.ClassDef):
                visit(child, f"{prefix}{child.name}.")
            else:
                visit(child, prefix)

    visit(tree, "")
    return spans


def enclosing_function(spans: list[tuple[str, int, int]], line: int) -> str | None:
    best = None
    for q, a, b in spans:
        if a <= line <= b and (best is None or (b - a) < (best[2] - best[1])):
            best = (q, a, b)
    return best[0] if best else None


def changed_functions(old: str, new: str) -> set[str]:
    """Qualified names of functions in ``new`` whose lines differ from ``old``."""
    spans = function_spans(new)
    sm = difflib.SequenceMatcher(a=old.splitlines(), b=new.splitlines(), autojunk=False)
    out: set[str] = set()
    for tag, _i1, _i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        lines = range(j1 + 1, j2 + 1) if j2 > j1 else [max(j1, 1)]
        for ln in lines:
            q = enclosing_function(spans, ln)
            if q:
                out.add(q)
    return out
