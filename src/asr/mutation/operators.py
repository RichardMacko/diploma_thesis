"""Domain-specific mutation operators for interruption safety.

Each operator models one way interruption-safe code typically regresses. A mutant is a
textual replacement of an exact AST node span, so the rest of the file is byte-identical and
the mutant diff is easy to inspect. Mutants that do not compile are discarded.

Implemented operators (see ``skills/test-evaluation-mutation/SKILL.md`` for rationale):

* ``remove-shield``             CancelScope(shield=True) -> shield=False ; asyncio.shield(x) -> x
* ``drop-cancel-checkpoint``    ``await checkpoint_if_cancelled()`` & friends -> ``pass``
* ``delete-finally-body``       body of ``finally:`` -> ``pass``
* ``narrow-base-exception``     ``except BaseException`` / bare ``except`` -> ``except Exception``
* ``swallow-cancellation``      bare ``raise`` in a cancellation/BaseException handler -> ``pass``
* ``drop-cleanup-call``         statement calling close/release/rollback/cleanup/... -> ``pass``
"""
from __future__ import annotations

import ast
import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Callable, Iterable

from asr.mutation.scope import enclosing_function, function_spans


@dataclass
class Mutant:
    id: str
    operator: str
    file: str
    line: int
    function: str | None
    description: str
    original: str
    replacement: str
    start: tuple[int, int]          # (line, col) 1-based line, character column
    end: tuple[int, int]
    sha: str = ""

    def apply(self, source: str) -> str:
        lines = source.splitlines(keepends=True)
        a = _offset(lines, *self.start)
        b = _offset(lines, *self.end)
        return source[:a] + self.replacement + source[b:]

    def to_dict(self) -> dict:
        return asdict(self)


def _offset(lines: list[str], line: int, col: int) -> int:
    return sum(len(l) for l in lines[:line - 1]) + col


def _char_col(lines: list[str], line: int, byte_col: int) -> int:
    """AST columns are UTF-8 byte offsets; convert to character offsets."""
    return len(lines[line - 1].encode("utf-8")[:byte_col].decode("utf-8", "replace"))


class Operator:
    name = "abstract"
    description = ""
    # the interruption-safety property a test must check to kill this mutant
    property = ""

    def candidates(self, tree: ast.AST) -> Iterable[tuple[ast.AST, str, str]]:
        """Yield (node, replacement_text, description); the node's span gets replaced."""
        raise NotImplementedError


OPERATORS: dict[str, Operator] = {}


def register(cls: type[Operator]) -> type[Operator]:
    OPERATORS[cls.name] = cls()
    return cls


# --------------------------------------------------------------------------- helpers
def _name_of(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return _name_of(node.func)
    return ""


def _dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return _dotted(node.value) + "." + node.attr
    if isinstance(node, ast.Call):
        return _dotted(node.func) + "()"
    return ""


def _walk_no_nested_defs(nodes: list[ast.stmt]) -> Iterable[ast.AST]:
    stack = list(nodes)
    while stack:
        n = stack.pop()
        yield n
        for c in ast.iter_child_nodes(n):
            if not isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                stack.append(c)


_CHECKPOINTS = {"checkpoint", "checkpoint_if_cancelled", "cancel_shielded_checkpoint"}
_CLEANUP = re.compile(r"(^|_)(a?close|release|rollback|cleanup|disconnect|shutdown|unlink|rmtree|"
                      r"discard|invalidate|dispose|terminate|__a?exit__|remove)(_|$)", re.I)


def _is_cancellation_type(node: ast.AST | None) -> bool:
    if node is None:
        return False
    if isinstance(node, ast.Tuple):
        return any(_is_cancellation_type(e) for e in node.elts)
    text = _dotted(node)
    return "Cancelled" in text or "get_cancelled_exc_class" in text or text.endswith("BaseException")


# --------------------------------------------------------------------------- operators
@register
class RemoveShield(Operator):
    name = "remove-shield"
    description = "Cleanup is no longer protected from cancellation."
    property = "cleanup completes even when the task is cancelled during it"

    def candidates(self, tree):
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for kw in node.keywords:
                if kw.arg == "shield" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    yield kw.value, "False", f"{_dotted(node.func)}(shield=True) -> shield=False"
            if _name_of(node.func) == "shield" and len(node.args) == 1 and not node.keywords:
                yield node, ast.unparse(node.args[0]), f"{_dotted(node.func)}(x) -> x"


@register
class DropCancelCheckpoint(Operator):
    name = "drop-cancel-checkpoint"
    description = "A pending cancellation is no longer delivered after shielded work."
    property = "a pending cancellation is re-raised to the caller"

    def candidates(self, tree):
        for node in ast.walk(tree):
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Await) and \
                    isinstance(node.value.value, ast.Call):
                call = node.value.value
                fname = _name_of(call.func)
                if fname in _CHECKPOINTS or (fname == "sleep" and call.args and
                                             isinstance(call.args[0], ast.Constant) and call.args[0].value == 0):
                    yield node, "pass", f"removed `await {_dotted(call.func)}()`"


@register
class DeleteFinallyBody(Operator):
    name = "delete-finally-body"
    description = "Cleanup in a finally block no longer runs."
    property = "resources are released on every exit path"

    def candidates(self, tree):
        for node in ast.walk(tree):
            if isinstance(node, (ast.Try, getattr(ast, "TryStar", ast.Try))) and node.finalbody:
                first, last = node.finalbody[0], node.finalbody[-1]
                yield (first, last), "pass", f"emptied finally block ({len(node.finalbody)} statement(s))"


@register
class NarrowBaseException(Operator):
    name = "narrow-base-exception"
    description = "Handler no longer runs for cancellation (BaseException subclasses)."
    property = "cleanup/handling also runs when interrupted by cancellation"

    def candidates(self, tree):
        for node in ast.walk(tree):
            if not isinstance(node, ast.ExceptHandler):
                continue
            t = node.type
            if t is None:
                yield ("bare-except", node), "except Exception", "bare `except:` -> `except Exception:`"
            elif isinstance(t, ast.Name) and t.id == "BaseException":
                yield t, "Exception", "`except BaseException` -> `except Exception`"
            elif isinstance(t, ast.Tuple):
                for e in t.elts:
                    if isinstance(e, ast.Name) and e.id == "BaseException":
                        yield e, "Exception", "BaseException in handler tuple -> Exception"


@register
class SwallowCancellation(Operator):
    name = "swallow-cancellation"
    description = "Cancellation is caught and not re-raised."
    property = "cancellation propagates to the caller"

    def candidates(self, tree):
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and _is_cancellation_type(node.type):
                for sub in _walk_no_nested_defs(node.body):
                    if isinstance(sub, ast.Raise) and sub.exc is None:
                        yield sub, "pass", f"swallowed `{_dotted(node.type) if node.type else 'except'}` " \
                                           f"instead of re-raising"


@register
class DropCleanupCall(Operator):
    name = "drop-cleanup-call"
    description = "A release/close/rollback/cleanup call is removed."
    property = "the resource is released"

    def candidates(self, tree):
        for node in ast.walk(tree):
            if not isinstance(node, ast.Expr):
                continue
            value = node.value.value if isinstance(node.value, ast.Await) else node.value
            if not isinstance(value, ast.Call):
                continue
            names = [_name_of(value.func)] + [_name_of(a) for a in value.args
                                              if isinstance(a, (ast.Attribute, ast.Name))]
            hit = next((n for n in names if n and _CLEANUP.search(n)), None)
            if hit:
                yield node, "pass", f"removed cleanup call `{ast.unparse(value)[:80]}`"


# --------------------------------------------------------------------------- generation
def _span(target, lines):
    if isinstance(target, tuple) and target and target[0] == "bare-except":
        h = target[1]
        c = _char_col(lines, h.lineno, h.col_offset)
        return (h.lineno, c), (h.lineno, c + len("except"))
    if isinstance(target, tuple):
        first, last = target
    else:
        first = last = target
    s = (first.lineno, _char_col(lines, first.lineno, first.col_offset))
    e = (last.end_lineno, _char_col(lines, last.end_lineno, last.end_col_offset))
    return s, e


def generate_mutants(source: str, file: str, operators: list[str] | None = None,
                     functions: set[str] | None = None,
                     line_filter: Callable[[int], bool] | None = None) -> list[Mutant]:
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    spans = function_spans(source)
    seen: set[str] = set()
    out: list[Mutant] = []
    for opname in operators or list(OPERATORS):
        op = OPERATORS[opname]
        for target, replacement, desc in op.candidates(tree):
            start, end = _span(target, lines)
            func = enclosing_function(spans, start[0])
            if functions is not None and func not in functions:
                continue
            if line_filter and not line_filter(start[0]):
                continue
            m = Mutant(id="", operator=op.name, file=file, line=start[0], function=func, description=desc,
                       original="", replacement=replacement, start=start, end=end)
            a, b = _offset(lines, *start), _offset(lines, *end)
            m.original = source[a:b]
            mutated = m.apply(source)
            if mutated == source:
                continue
            try:
                compile(mutated, file, "exec")
            except SyntaxError:
                continue
            digest = hashlib.sha256(mutated.encode()).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            m.sha = digest[:12]
            out.append(m)
    for i, m in enumerate(sorted(out, key=lambda m: (m.file, m.line, m.operator)), 1):
        m.id = f"M{i:02d}"
    return sorted(out, key=lambda m: m.id)
