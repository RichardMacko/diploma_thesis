"""Exploratory mode, step 1: scan a revision for suspected interruption-safety problems (phase F6).

Purely static (``git show`` + ``ast``; nothing is executed). Every async function of every source
file is checked by four rules. They describe the same bug classes that the mutation operators
inject (``asr.mutation.operators``), seen from the other side: places where the protection that an
operator would remove is missing.

  unshielded-cleanup-await   an ``await`` in a ``finally`` block or in a handler that catches
                             cancellation, outside a shielded cancel scope: when the task is
                             cancelled, the cleanup itself is interrupted at that await
  cleanup-after-await        a cleanup call (close/release/...) placed after an ``await`` in the
                             same block, not in ``finally``: cancellation at the await skips it
  state-restore-after-await  ``self.x`` changed before an ``await`` and set again after it, not in
                             ``finally``: cancellation at the await leaves the object inconsistent
  swallowed-cancellation     a handler that catches cancellation (``BaseException``, ``Cancelled``,
                             ``get_cancelled_exc_class()``, bare ``except``) and never re-raises
  interruptible-cleanup-method  (added in rule version 2) an async cleanup method (``aclose``,
                             ``cleanup``, ``__aexit__``, ...) whose first await is not shielded: a
                             cancelled caller interrupts the cleanup half-way (counterpart of the
                             ``remove-shield`` operator)

A finding is a *hypothesis*. It becomes a task only through review (``create_task_from_finding``),
and the experiment decides: a stable failing test confirms it, otherwise it stays unconfirmed.

Finding ids are a hash of (file, function, rule, statement), not of line numbers, so the same
code has the same id in scans of different revisions. ``RULES_VERSION`` is recorded in every scan
and recall measurement.
"""
from __future__ import annotations

import ast
import hashlib
import re
from dataclasses import dataclass
from typing import Any, Iterable

from asr.intake.mining import is_source_file
from asr.intake.models import Finding
from asr.mutation.operators import _CLEANUP, _is_cancellation_type
from asr.util import git
from asr.workspace.mirror import Mirror

RULES_VERSION = 2
RULES = {
    "unshielded-cleanup-await": "await inside finally / a cancellation handler, outside a shielded cancel scope",
    "cleanup-after-await": "cleanup call after an await in the same block, not protected by finally",
    "state-restore-after-await": "attribute changed before an await and restored after it, not in finally",
    "swallowed-cancellation": "cancellation is caught and not re-raised",
    "interruptible-cleanup-method": "the first await of an async cleanup method is not shielded from cancellation",
}
_TRIVIAL_AWAITS = re.compile(r"^(checkpoint|checkpoint_if_cancelled|cancel_shielded_checkpoint|sleep)$")
CONFIDENCE_ORDER = {"high": 0, "medium": 1, "low": 2}
_ACQUIRE = ("acquire", "open", "connect", "start", "add", "append", "put", "register", "create", "spawn", "lock")


@dataclass
class _Ctx:
    in_finally: bool = False
    in_cancel_handler: bool = False
    shielded: bool = False


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Await):
        node = node.value
    if isinstance(node, ast.Call):
        f = node.func
        if isinstance(f, ast.Attribute):
            return f.attr
        if isinstance(f, ast.Name):
            return f.id
    return ""


def _is_shield_item(item: ast.withitem) -> bool:
    """``CancelScope(shield=True)``, ``move_on_after(..., shield=True)`` or a project helper whose
    name says it shields (httpcore's ``AsyncShieldCancellation()``)."""
    c = item.context_expr
    if not isinstance(c, ast.Call):
        return False
    return "shield" in _call_name(c).lower() or any(k.arg == "shield" and getattr(k.value, "value", None) is True
                                                     for k in c.keywords)


def _walk(nodes: Iterable[ast.AST]) -> Iterable[ast.AST]:
    """All nodes below ``nodes`` without entering nested functions, lambdas or classes."""
    stack = list(nodes)
    while stack:
        n = stack.pop()
        yield n
        stack.extend(c for c in ast.iter_child_nodes(n)
                     if not isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)))


def _awaits(node: ast.AST) -> list[ast.Await]:
    return [n for n in _walk([node]) if isinstance(n, ast.Await)]


def _shield_wrapped(aw: ast.Await) -> bool:
    return _call_name(aw) == "shield"          # await asyncio.shield(...)


def _self_attrs_assigned(stmt: ast.stmt) -> set[str]:
    out = set()
    targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target] if isinstance(stmt, ast.AugAssign) else []
    for t in targets:
        if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
            out.add(t.attr)
    return out


def _reraises(handler: ast.ExceptHandler) -> bool:
    for n in _walk(handler.body):
        if isinstance(n, ast.Raise):
            return True
    return False


class _FunctionScanner:
    def __init__(self, file: str, qualname: str, fn: ast.AsyncFunctionDef, lines: list[str]):
        self.file, self.qualname, self.fn, self.lines = file, qualname, fn, lines
        self.hits: list[dict[str, Any]] = []

    def hit(self, rule: str, node: ast.AST, confidence: str, detail: str) -> None:
        self.hits.append({"rule": rule, "line": node.lineno, "confidence": confidence, "detail": detail,
                          "statement": ast.unparse(node).splitlines()[0][:160]})

    def run(self) -> list[dict[str, Any]]:
        self.block(self.fn.body, _Ctx())
        if _CLEANUP.search(self.fn.name):
            self.cleanup_method()
        return self.hits

    def cleanup_method(self) -> None:
        """The first non-trivial await of a cleanup method, if it is outside any shielded scope."""
        shielded: list[tuple[int, int]] = []
        for n in _walk(self.fn.body):
            if isinstance(n, (ast.With, ast.AsyncWith)) and any(_is_shield_item(i) for i in n.items):
                shielded.append((n.lineno, n.end_lineno or n.lineno))
        awaits = sorted((a for a in _awaits(ast.Module(body=self.fn.body, type_ignores=[]))
                         if not _TRIVIAL_AWAITS.match(_call_name(a) or "")), key=lambda a: (a.lineno, a.col_offset))
        if not awaits:
            return
        aw = awaits[0]
        if _shield_wrapped(aw) or any(a <= aw.lineno <= b for a, b in shielded):
            return
        names = {_call_name(n) for n in _walk([aw]) if isinstance(n, ast.Call)}
        names |= {n.attr for n in _walk([aw]) if isinstance(n, ast.Attribute)}
        does_cleanup = any(_CLEANUP.search(x or "") for x in names)
        self.hit("interruptible-cleanup-method", aw, "medium" if does_cleanup else "low",
                 f"cleanup method {self.fn.name}() awaits `{_call_name(aw) or '...'}(...)` without shielding it "
                 "from cancellation")

    # -- statement lists --------------------------------------------------------------------------------
    def block(self, body: list[ast.stmt], ctx: _Ctx) -> None:
        self.sequence_rules(body, ctx)
        for stmt in body:
            self.stmt(stmt, ctx)

    def stmt(self, s: ast.stmt, ctx: _Ctx) -> None:
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(s, (ast.With, ast.AsyncWith)):
            inner = _Ctx(ctx.in_finally, ctx.in_cancel_handler, ctx.shielded or any(_is_shield_item(i) for i in s.items))
            self.check_awaits_in(s.items, ctx)
            self.block(s.body, inner)
            return
        if isinstance(s, (ast.Try, getattr(ast, "TryStar", ast.Try))):
            self.block(s.body, ctx)
            for h in s.handlers:
                cancel = h.type is None or _is_cancellation_type(h.type)
                if cancel and not _reraises(h):
                    what = ast.unparse(h.type) if h.type else "bare except"
                    self.hit("swallowed-cancellation", h, "medium" if h.type is not None else "low",
                             f"`except {what}` catches cancellation and does not re-raise it")
                self.block(h.body, _Ctx(ctx.in_finally, ctx.in_cancel_handler or cancel, ctx.shielded))
            self.block(s.orelse, ctx)
            self.block(s.finalbody, _Ctx(True, ctx.in_cancel_handler, ctx.shielded))
            return
        if isinstance(s, (ast.If, ast.For, ast.AsyncFor, ast.While)):
            self.check_awaits_in([getattr(s, "test", None) or getattr(s, "iter", None)], ctx)
            self.block(s.body, ctx)
            self.block(s.orelse, ctx)
            return
        if isinstance(s, ast.Match):
            for case in s.cases:
                self.block(case.body, ctx)
            return
        self.check_awaits_in([s], ctx)

    def check_awaits_in(self, nodes, ctx: _Ctx) -> None:
        if not (ctx.in_finally or ctx.in_cancel_handler) or ctx.shielded:
            return
        for n in nodes:
            if n is None:
                continue
            for aw in _awaits(n if isinstance(n, ast.AST) else n.context_expr):
                if _shield_wrapped(aw):
                    continue
                name = _call_name(aw)
                where = "finally block" if ctx.in_finally else "cancellation handler"
                self.hit("unshielded-cleanup-await", aw, "medium" if _CLEANUP.search(name or "") else "low",
                         f"`await {name or '...'}(...)` in a {where} is not shielded from cancellation")

    # -- rules over a straight-line block ------------------------------------------------------------------
    def sequence_rules(self, body: list[ast.stmt], ctx: _Ctx) -> None:
        if ctx.in_finally:
            return
        first_await = None
        acquired = False
        assigned_before: dict[str, ast.stmt] = {}
        for i, s in enumerate(body):
            if isinstance(s, (ast.Try, ast.With, ast.AsyncWith, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if isinstance(s, ast.Try) and s.finalbody:
                    break                          # what follows is guarded by the try's own design
                if _awaits(s) and first_await is None:
                    first_await = s
                continue
            if first_await is None:
                acquired = acquired or any(_call_name(n).lower().startswith(_ACQUIRE) for n in _walk([s])
                                           if isinstance(n, ast.Call))
                for a in _self_attrs_assigned(s):
                    assigned_before[a] = s
            else:
                if isinstance(s, ast.Expr):
                    name = _call_name(s.value)
                    if name and _CLEANUP.search(name):
                        self.hit("cleanup-after-await", s, "medium" if acquired else "low",
                                 f"`{name}()` runs only if the await at line {first_await.lineno} is not cancelled")
                for a in _self_attrs_assigned(s):
                    if a in assigned_before:
                        self.hit("state-restore-after-await", s, "medium",
                                 f"`self.{a}` is set at line {assigned_before[a].lineno} and again here; cancellation "
                                 f"at the await on line {first_await.lineno} leaves the intermediate value")
                        assigned_before.pop(a)
            if first_await is None and _awaits(s) and not isinstance(s, ast.Return):
                first_await = s


def _functions(tree: ast.AST) -> list[tuple[str, ast.AsyncFunctionDef]]:
    out: list[tuple[str, ast.AsyncFunctionDef]] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for c in ast.iter_child_nodes(node):
            if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = f"{prefix}{c.name}"
                if isinstance(c, ast.AsyncFunctionDef):
                    out.append((q, c))
                visit(c, q + ".")
            elif isinstance(c, ast.ClassDef):
                visit(c, f"{prefix}{c.name}.")
            else:
                visit(c, prefix)

    visit(tree, "")
    return out


def finding_id(file: str, function: str, rule: str, statement: str) -> str:
    h = hashlib.sha256(f"{file}\0{function}\0{rule}\0{statement}".encode()).hexdigest()
    return f"f{h[:10]}"


def scan_source(source: str, file: str, revision: str = "") -> list[Finding]:
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return []
    lines = source.splitlines()
    found: dict[str, Finding] = {}
    for qual, fn in _functions(tree):
        for h in _FunctionScanner(file, qual, fn, lines).run():
            fid = finding_id(file, qual, h["rule"], h["statement"])
            if fid in found:
                continue
            found[fid] = Finding(id=fid, revision=revision, file=file, function=qual, rule=h["rule"],
                                 description=h["detail"], confidence=h["confidence"], line=h["line"],
                                 statement=h["statement"])
    return sorted(found.values(), key=lambda f: (f.line, f.rule))


def source_files(mirror: Mirror, rev: str) -> list[str]:
    out = git("--git-dir", str(mirror.path), "ls-tree", "-r", "--name-only", rev)
    return [p for p in out.splitlines() if p.endswith(".py") and is_source_file(p)]


def scan_revision(mirror: Mirror, rev: str, files: list[str] | None = None) -> dict[str, Any]:
    sha = mirror.resolve(rev)
    files = files if files is not None else source_files(mirror, sha)
    findings: list[Finding] = []
    for f in files:
        src = git("--git-dir", str(mirror.path), "show", f"{sha}:{f}", check=False)
        if src:
            findings.extend(scan_source(src, f, sha))
    findings.sort(key=lambda x: (CONFIDENCE_ORDER.get(x.confidence, 9), x.file, x.line))
    counts: dict[str, int] = {}
    for x in findings:
        counts[x.rule] = counts.get(x.rule, 0) + 1
    return {"revision": sha, "files_scanned": len(files), "rules_version": RULES_VERSION, "rules": RULES,
            "counts": counts,
            "findings": [x.to_dict() for x in findings]}


# --- measuring the scanner on historical fixes ---------------------------------------------------------
def _in_scope(function: str, changed: set[str]) -> bool:
    return any(function == c or function.startswith(c + ".") or c.startswith(function + ".") for c in changed)


def recall(mirror: Mirror, fixes: list[str]) -> dict[str, Any]:
    """Scan the buggy revision (first parent) of each known fix, restricted to the source files the
    fix changed, and check whether a finding lies in a function the fix changed. A hit means the
    scanner would have pointed a curator at the later-fixed code before the fix existed."""
    from asr.mutation.scope import changed_functions
    rows = []
    for fix in fixes:
        sha = mirror.resolve(fix)
        parent = git("--git-dir", str(mirror.path), "rev-parse", f"{sha}^1").strip()
        changed = git("--git-dir", str(mirror.path), "diff", "--name-only", parent, sha).splitlines()
        files = [f for f in changed if f.endswith(".py") and is_source_file(f)]
        scope: dict[str, set[str]] = {}
        for f in files:
            old = git("--git-dir", str(mirror.path), "show", f"{parent}:{f}", check=False)
            new = git("--git-dir", str(mirror.path), "show", f"{sha}:{f}", check=False)
            try:
                scope[f] = changed_functions(old, new) if old and new else set()
            except SyntaxError:
                scope[f] = set()
        res = scan_revision(mirror, parent, [f for f in files if scope.get(f)])
        hits = [x for x in res["findings"] if _in_scope(x["function"], scope.get(x["file"], set()))]
        rows.append({"fix": sha, "buggy": parent,
                     "changed_functions": {f: sorted(s) for f, s in scope.items() if s},
                     "findings_in_changed_files": len(res["findings"]),
                     "hit": bool(hits), "hits": [{k: h[k] for k in ("id", "rule", "confidence", "file", "function", "line")}
                                                 for h in hits]})
    measurable = [r for r in rows if r["changed_functions"]]
    return {"fixes": len(rows), "measurable": len(measurable), "hits": sum(r["hit"] for r in measurable),
            "recall": round(sum(r["hit"] for r in measurable) / len(measurable), 3) if measurable else None,
            "rows": rows}
