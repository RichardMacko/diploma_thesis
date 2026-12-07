"""Is a failing generated test a *bug reproduction* or a broken test?

A test that fails on the buggy code for a reason unrelated to the bug (an error in its own setup
or teardown, resources closed in the wrong order, a stray exception from a helper task, a
precondition that does not hold) also fails on every correct fix. Accepting it wastes the whole
repair stage and ends as ``fails-on-fixed`` in the hidden evaluation. ``judge_failure`` therefore
accepts a failure only as

* a hang (``timeout``);
* an **assertion that demonstrates an expected invariant**: it sits in the test body (or, with
  strong evidence, in the test's cleanup code - never in a fixture's setup or a ``setup_*``
  method), and its message/expression names one of the invariants the test is meant to check, or
  inspects the observable state named by the analysis, or ``pytest.raises`` expects a predicted
  exception (``DID NOT RAISE``);
* an escaping exception whose type is *predicted* by the bug report or the analysis (for example
  a report that says the call "raises RuntimeError"), unless it was raised in the test's own
  cleanup code.

Everything else is rejected with a reason precise enough for the test-fix loop. All checks are
deterministic (no model call) and project-independent: they use only the test's source (``ast``),
the traceback frames in the test file, and the expectations derived from the bug report, the
analysis and the chosen strategy (``Expectation``).
"""
from __future__ import annotations

import ast
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from asr.execution.pytest_runner import ASSERTION, EXCEPTION, EXCEPTION_GROUPS, TEST_ERROR, TIMEOUT, TestOutcome

_EXC_NAME = re.compile(r"\b([A-Z][A-Za-z0-9_]*(?:Error|Exception|Exit|Interrupt|Cancelled|Warning))\b")
_CODE_IDENT = re.compile(r"`([A-Za-z_][\w.]*)`|\b([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+|[a-z]+_[a-z0-9_]+)\b")
_PRECONDITION = re.compile(r"^\W*(precondition|pre-condition|setup|set-up|sanity|fixture|arrange)\b", re.I)
_DID_NOT_RAISE = re.compile(r"DID NOT RAISE <class '([\w.]+)'>")
_STOP = {"the", "and", "that", "with", "when", "after", "before", "from", "into", "not", "are", "must", "should",
         "this", "its", "has", "have", "been", "every", "each", "exit", "path", "paths", "state", "value"}

SETUP_FUNCS = {"setup", "setup_method", "setup_function", "setup_class", "setup_module", "setUp", "setUpClass",
               "asyncSetUp", "setUpModule"}
TEARDOWN_FUNCS = {"teardown", "teardown_method", "teardown_function", "teardown_class", "teardown_module",
                  "tearDown", "tearDownClass", "asyncTearDown", "tearDownModule"}


@dataclass
class Expectation:
    """What a genuine reproduction of this bug is expected to show."""
    predicted: set[str] = field(default_factory=set)      # exception types named by report / analysis
    invariants: list[str] = field(default_factory=list)   # invariant labels or phrases the test must check
    state: set[str] = field(default_factory=set)          # code identifiers of the observable state

    @property
    def informed(self) -> bool:
        """With nothing to compare against, assertions in the test body are taken at face value."""
        return bool(self.invariants or self.state)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["predicted"], d["state"] = sorted(self.predicted), sorted(self.state)
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "Expectation":
        d = d or {}
        return cls(set(d.get("predicted") or []), list(d.get("invariants") or []), set(d.get("state") or []))


def predicted_exceptions(*texts: str) -> set[str]:
    """Exception type names mentioned in the bug report / analysis (short names)."""
    out: set[str] = set()
    for t in texts:
        out |= set(_EXC_NAME.findall(t or ""))
    return out - set(EXCEPTION_GROUPS)


def state_identifiers(*texts: str) -> set[str]:
    """Code-like identifiers (``pool.available``, ``bytes_sent``, backticked names) in free text,
    reduced to their last component; prose words are ignored."""
    out: set[str] = set()
    for t in texts:
        for a, b in _CODE_IDENT.findall(t or ""):
            name = (a or b).split(".")[-1]
            if len(name) >= 3 and name.lower() not in _STOP:
                out.add(name)
    return out


def _tokens(text: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9]+", (text or "").lower()) if len(w) >= 3 and w not in _STOP]


def _stem(w: str) -> str:
    return w[:6] if len(w) >= 6 else w


def mentions_invariant(text: str, invariants: list[str]) -> str | None:
    """The first invariant named in ``text``: by its label (``resource-released`` ~ "resource
    released") or, for a phrase, by most of its content words (compared by stem, so "cancelled"
    matches "cancellation")."""
    norm = " " + " ".join(re.split(r"[^a-z0-9]+", (text or "").lower())) + " "
    stems = {_stem(w) for w in _tokens(text)}
    for inv in invariants:
        label = " ".join(re.split(r"[^a-z0-9]+", inv.lower())).strip()
        if label and f" {label} " in norm:
            return inv
        words = list(dict.fromkeys(_stem(w) for w in _tokens(inv)))
        if not words:
            continue
        hit = sum(w in stems for w in words)
        if (len(words) == 1 and hit == 1) or (len(words) >= 2 and hit >= max(2, -(-2 * len(words) // 3))):
            return inv
    return None


def _relates(type_name: str, invariants: list[str]) -> bool:
    """An expected exception type relates to an invariant when a word of its name shares a stem
    with one of the invariant's words (``CancelledError`` ~ ``cancellation-propagated``)."""
    words = {_stem(w.lower()) for w in re.findall(r"[A-Z][a-z0-9]+|[a-z0-9]+", type_name.split(".")[-1])
             if len(w) >= 4 and w.lower() not in ("error", "exception", "warning")}
    return any(words & {_stem(w) for w in _tokens(inv)} for inv in invariants)


def cleanup_lines(test_src: str) -> dict[int, str]:
    """Line -> "finally block" / "except handler" for every line of the test file that belongs to
    cleanup or error-handling code written by the test itself."""
    try:
        tree = ast.parse(test_src)
    except SyntaxError:
        return {}
    out: dict[int, str] = {}

    def mark(stmts: list[ast.stmt], what: str) -> None:
        for s in stmts:
            for ln in range(s.lineno, (s.end_lineno or s.lineno) + 1):
                out.setdefault(ln, what)

    for node in ast.walk(tree):
        if isinstance(node, (ast.Try, getattr(ast, "TryStar", ast.Try))):
            mark(node.finalbody, "finally block")
            for h in node.handlers:
                mark(h.body, "except handler")
    return out


def _is_fixture(fn: ast.AST) -> bool:
    for d in getattr(fn, "decorator_list", []):
        target = d.func if isinstance(d, ast.Call) else d
        name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
        if name == "fixture" or name.endswith("_fixture"):
            return True
    return False


@dataclass
class AssertionSite:
    line: int
    role: str          # body | cleanup | fixture-setup | fixture-teardown | setup | teardown
    kind: str          # assert | fail | raises | other
    text: str          # source of the statement (assert expression + message, fail/raises arguments)
    expression: str    # the asserted expression only (for state identifiers)
    expected: list[str]  # exception types a ``pytest.raises`` expects


def assertion_site(test_src: str, line: int) -> AssertionSite | None:
    """The statement of the test file at ``line`` and the role of the code it belongs to."""
    try:
        tree = ast.parse(test_src)
    except SyntaxError:
        return None
    stmt, func = None, None
    for node in ast.walk(tree):
        end = getattr(node, "end_lineno", None)
        if not end or not (node.lineno <= line <= end):
            continue
        if isinstance(node, ast.stmt) and not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if stmt is None or (node.lineno >= stmt.lineno and end <= stmt.end_lineno):
                stmt = node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if func is None or node.lineno >= func.lineno:
                func = node
    if stmt is None:
        return None
    seg = lambda n: (ast.get_source_segment(test_src, n) or "") if n is not None else ""  # noqa: E731
    kind, text, expr, expected = "other", seg(stmt), "", []
    if isinstance(stmt, ast.Assert):
        kind, expr = "assert", seg(stmt.test)
    elif isinstance(stmt, (ast.With, ast.AsyncWith)):
        for item in stmt.items:
            call = item.context_expr
            if isinstance(call, ast.Call) and getattr(call.func, "attr", getattr(call.func, "id", "")) == "raises":
                kind = "raises"
                text = seg(call)
                for a in call.args[:1]:
                    names = a.elts if isinstance(a, ast.Tuple) else [a]
                    expected += [seg(n).split(".")[-1].rstrip("()") for n in names]
    elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) and \
            getattr(stmt.value.func, "attr", getattr(stmt.value.func, "id", "")) == "fail":
        kind = "fail"
    cleanup = cleanup_lines(test_src).get(line)
    role = "cleanup" if cleanup else "body"
    if func is not None:
        if func.name in SETUP_FUNCS:
            role = "setup"
        elif func.name in TEARDOWN_FUNCS:
            role = "teardown"
        elif _is_fixture(func):
            yields = [n.lineno for n in ast.walk(func) if isinstance(n, (ast.Yield, ast.YieldFrom))]
            role = "fixture-teardown" if yields and line > min(yields) else "fixture-setup"
    return AssertionSite(line, role, kind, text, expr, expected)


def _test_frame_lines(o: TestOutcome, test_path: str) -> list[int]:
    lines = []
    for f in o.frames:
        path, _, ln = f.rpartition(":")
        if path.replace("\\", "/").endswith(test_path) and ln.isdigit():
            lines.append(int(ln))
    return lines


def _first_line(text: str) -> str:
    return (text or "").strip().splitlines()[0][:160] if (text or "").strip() else ""


def judge_assertion(o: TestOutcome, test_path: str, test_src: str, expect: Expectation) -> tuple[bool, str]:
    """Does this assertion failure demonstrate an expected invariant?"""
    frames = _test_frame_lines(o, test_path)
    site = assertion_site(test_src, frames[-1]) if frames and test_src else None
    message = _first_line(o.message)
    if site is None:     # no frame in the test file: judged by the failure message alone
        if not expect.informed or mentions_invariant(message, expect.invariants):
            return True, f"{o.nodeid}: assertion ({message[:80]})"
        return False, (f"{o.nodeid}: assertion failure that names none of the expected invariants "
                       f"({', '.join(expect.invariants) or '-'}): {message}")
    where = f"line {site.line}"
    if site.role in ("setup", "fixture-setup"):
        return False, (f"{o.nodeid}: assertion in the test's own setup ({where}, {site.role}) - a precondition "
                       "failed before the code under test could violate any invariant")
    own_text = f"{site.text}\n{message}"
    if site.kind == "assert" and _PRECONDITION.match(_assert_message(site.text)):
        return False, f"{o.nodeid}: the failing assertion is labelled as a precondition/setup check ({where})"
    strong = mentions_invariant(own_text, expect.invariants)
    expected_types = site.expected + _DID_NOT_RAISE.findall(o.message or "")
    raised = [t.split(".")[-1] for t in expected_types
              if t.split(".")[-1] in expect.predicted or _relates(t, expect.invariants)]
    if raised:
        strong = strong or f"raises {', '.join(raised)}"
    if strong:
        return True, f"{o.nodeid}: assertion demonstrates invariant {strong!r} ({where}, {site.role})"
    if site.kind == "other":     # AssertionError raised inside the code under test, called from this line
        if site.role == "body":
            return True, f"{o.nodeid}: assertion raised by the code under test (called at {where})"
        return False, f"{o.nodeid}: assertion raised from the test's {site.role} code ({where}), not from its checks"
    weak = sorted(expect.state & set(re.findall(r"[A-Za-z_]\w*", site.expression or site.text)))
    if weak and site.role == "body":
        return True, f"{o.nodeid}: assertion on the observable state {weak} ({where})"
    if not expect.informed and site.role == "body":
        return True, f"{o.nodeid}: assertion ({where})"
    expected = ", ".join(expect.invariants) or "-"
    if site.role != "body":
        return False, (f"{o.nodeid}: assertion in the test's {site.role.replace('fixture-', 'fixture ')} code ({where}) "
                       f"that does not name an expected invariant ({expected}) - a cleanup check of the test, "
                       "not evidence of the bug")
    return False, (f"{o.nodeid}: the failing assertion ({where}: {site.text.splitlines()[0][:100]}) names none of "
                   f"the expected invariants ({expected}) and does not inspect the observable state. Assert the "
                   "invariant explicitly, with a message that names it")


def _assert_message(src: str) -> str:
    try:
        node = ast.parse(src.strip()).body[0]
    except (SyntaxError, IndexError):
        return ""
    if isinstance(node, ast.Assert) and node.msg is not None:
        if isinstance(node.msg, ast.Constant) and isinstance(node.msg.value, str):
            return node.msg.value
        if isinstance(node.msg, ast.JoinedStr):
            return "".join(v.value for v in node.msg.values if isinstance(v, ast.Constant) and isinstance(v.value, str))
        return ast.get_source_segment(src.strip(), node.msg) or ""
    return ""


def judge_failure(o: TestOutcome, test_path: str, cleanup: dict[int, str], predicted: set[str] | Expectation,
                  test_src: str = "") -> tuple[bool, str]:
    """(is a bug signal, reason) for one failing test outcome."""
    expect = predicted if isinstance(predicted, Expectation) else Expectation(predicted=set(predicted))
    frames = _test_frame_lines(o, test_path)
    # Python lists frames outermost first: the last test-file frame is where the error left the test's code
    where = cleanup.get(frames[-1]) if frames else None
    leaf = [t for t in o.exception_types if t not in EXCEPTION_GROUPS and t != "AssertionError"]
    if o.kind == TEST_ERROR:
        return False, f"{o.nodeid}: error in the test itself ({_first_line(o.message)})"
    if o.kind == TIMEOUT:
        return True, f"{o.nodeid}: {o.kind}"
    if o.kind == ASSERTION:
        return judge_assertion(o, test_path, test_src, expect)
    if o.kind == EXCEPTION and where:
        return False, (f"{o.nodeid}: the exception escapes from the test's own {where} (line {frames[-1]}), "
                       "i.e. from its cleanup code, not from the code under test")
    if o.kind == EXCEPTION:
        unpredicted = [t for t in leaf if t not in expect.predicted]
        if leaf and not unpredicted:
            return True, f"{o.nodeid}: raises {', '.join(leaf)}, as the bug report/analysis predicts"
        shown = ", ".join(unpredicted or leaf or ["an exception"])
        return False, (f"{o.nodeid}: fails with {shown}, which neither the bug report nor the analysis predicts, and no "
                       "invariant assertion failed. This usually means an error in the test's own setup or teardown "
                       "(e.g. a server or listener closed while still in use, a helper task that crashes)")
    return False, f"{o.nodeid}: unexpected failure kind {o.kind}"


def judge_failures(outcomes: list[TestOutcome], test_path: str, test_src: str,
                   predicted: set[str] | Expectation) -> tuple[bool, list[str]]:
    """All failing tests must be bug signals: one test failing for an unrelated reason makes the
    file fail on the fixed code as well."""
    cleanup = cleanup_lines(test_src)
    bad = []
    for o in outcomes:
        if o.outcome in ("failed", "error"):
            ok, why = judge_failure(o, test_path, cleanup, predicted, test_src)
            if not ok:
                bad.append(why)
    return not bad, bad
