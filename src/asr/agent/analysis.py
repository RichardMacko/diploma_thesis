"""Stage: repository + bug analysis (static facts first, then model analysis)."""
from __future__ import annotations

import ast
import re
from typing import Any

from asr.agent.context import AgentContext
from asr.llm.parsing import extract_json

_FRAMEWORK_IMPORT = re.compile(r"^\s*(?:import|from)\s+(anyio|trio|asyncio)\b", re.M)
_KEYWORDS = ["cancel", "cancelled", "cancellation", "timeout", "interrupt", "disconnect", "close", "aclose",
             "leak", "leaks", "hang", "hangs", "shield", "abort", "exception", "cleanup", "release", "rollback",
             "pool", "connection", "lock", "transaction", "file", "directory", "socket", "stream", "thread"]
_RESOURCE_WORDS = {"file": "file", "tempfile": "file", "directory": "directory", "dir": "directory",
                   "connection": "connection", "socket": "socket", "lock": "lock", "semaphore": "lock",
                   "pool": "pool", "transaction": "transaction", "stream": "stream", "thread": "thread",
                   "task": "task", "cursor": "connection"}
_TRIGGERS = {"cancellation": ["cancel"], "timeout": ["timeout", "deadline"], "exception": ["exception", "raises", "error"],
             "early-close": ["aclose", "early close", "closed early"], "disconnect": ["disconnect"]}


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z_]+", text.lower()))


def identifiers_in(text: str) -> list[str]:
    ids = re.findall(r"`([A-Za-z_][\w.]*)(?:\(\))?`", text)
    ids += re.findall(r"\b([A-Z][a-zA-Z0-9]+(?:\.[a-z_][a-z0-9_]*)?)(?:\(\))?", text)
    ids += re.findall(r"\b([a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*)\(\)", text)
    ids += re.findall(r"(?<![\w.])([a-z_][a-z0-9_]{2,})\(\)", text)        # bare calls: connect_tcp()
    return list(dict.fromkeys(i for i in ids if len(i) > 3))


def index_definitions(sb, files: list[str]) -> dict[str, list[tuple[str, int]]]:
    idx: dict[str, list[tuple[str, int]]] = {}
    for f in files:
        try:
            tree = ast.parse(sb.read(f))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                idx.setdefault(node.name, []).append((f, node.lineno))
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        idx.setdefault(f"{node.name}.{item.name}", []).append((f, item.lineno))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.col_offset == 0:
                idx.setdefault(node.name, []).append((f, node.lineno))
    return idx


def interruption_facts(source: str, cls: str | None = None) -> list[str]:
    """Static interruption-safety facts per async function (optionally inside one class)."""
    tree = ast.parse(source)
    facts = []
    scopes: list[tuple[str, ast.AST]] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and (cls is None or node.name == cls):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    scopes.append((f"{node.name}.{item.name}", item))
        elif cls is None and isinstance(node, ast.AsyncFunctionDef):
            scopes.append((node.name, node))
    for name, fn in scopes:
        if not isinstance(fn, ast.AsyncFunctionDef):
            continue
        awaits, shielded, finals, handlers, checkpoints = [], 0, 0, [], 0
        shield_ranges = []
        for n in ast.walk(fn):
            if isinstance(n, (ast.With, ast.AsyncWith)):
                for it in n.items:
                    c = it.context_expr
                    if isinstance(c, ast.Call) and any(k.arg == "shield" and getattr(k.value, "value", None) is True
                                                       for k in c.keywords):
                        shield_ranges.append((n.lineno, n.end_lineno))
            if isinstance(n, ast.Try) and n.finalbody:
                finals += 1
            if isinstance(n, ast.ExceptHandler):
                handlers.append(ast.unparse(n.type) if n.type else "<bare>")
        for n in ast.walk(fn):
            if isinstance(n, ast.Await):
                text = ast.unparse(n.value)[:70]
                inside = any(a <= n.lineno <= b for a, b in shield_ranges)
                shielded += inside
                if "checkpoint" in text:
                    checkpoints += 1
                awaits.append(f"`await {text}`" + (" (shielded)" if inside else ""))
        if not awaits:
            continue
        parts = [f"{len(awaits)} await point(s): " + "; ".join(awaits[:6])]
        if finals:
            parts.append(f"{finals} finally block(s)")
        if handlers:
            parts.append("handlers: " + ", ".join(handlers))
        if not shielded:
            parts.append("no shielded await")
        facts.append(f"{name}: " + ", ".join(parts))
    return facts


def static_analysis(ctx: AgentContext) -> dict[str, Any]:
    sb, task = ctx.sandbox, ctx.task
    files = [f for f in sb.python_files() if not re.search(r"(^|/)(tests?|docs?|examples?)/", f)]
    tests = [f for f in sb.python_files() if re.search(r"(^|/)tests?/", f)]
    fw_counts: dict[str, int] = {}
    for f in files:
        for m in _FRAMEWORK_IMPORT.findall(sb.read(f)):
            fw_counts[m] = fw_counts.get(m, 0) + 1
    project_cfg = "".join(sb.read(p) for p in ("pyproject.toml", "setup.cfg", "pytest.ini", "tox.ini") if sb.exists(p))
    conftest = "".join(sb.read(t) for t in tests if t.endswith("conftest.py"))
    test_infra = []
    if "anyio_backend" in conftest or "anyio" in project_cfg and "pytest" in project_cfg:
        test_infra.append("anyio pytest plugin (tests parametrised over anyio_backend)")
    if "pytest-asyncio" in project_cfg or "asyncio_mode" in project_cfg:
        test_infra.append("pytest-asyncio")
    if "pytest-trio" in project_cfg:
        test_infra.append("pytest-trio")
    if "timeout" in project_cfg:
        test_infra.append("pytest-timeout configured")

    report = f"{task.bug_title}\n{task.bug_report}"
    words = _words(report)
    idx = index_definitions(sb, files)
    mentioned = identifiers_in(report)
    locations = []
    for ident in mentioned:
        for f, line in idx.get(ident, []) + idx.get(ident.split(".")[-1] if "." in ident else "", []):
            locations.append({"identifier": ident, "file": f, "line": line})
    candidate_files, localisation = rank_files(task.bug_title, mentioned, idx, task.source_hints,
                                               [l["file"] for l in locations])
    classes = [i for i in mentioned if i in idx and "." not in i]
    facts = []
    for f in candidate_files[:3]:
        src = sb.read(f)
        for cls in classes or [None]:
            try:
                facts += [f"{f} :: {x}" for x in interruption_facts(src, cls)]
            except SyntaxError:
                pass
    triggers = sorted(t for t, kws in _TRIGGERS.items() if any(k in report.lower() for k in kws))
    features = {
        "frameworks": {k for k, v in fw_counts.items() if v},
        "keywords": {k for k in _KEYWORDS if k in words},
        "resources": {v for k, v in _RESOURCE_WORDS.items() if k in words},
        "interruption_types": set(triggers),
    }
    return {"framework_imports": fw_counts, "test_infrastructure": test_infra,
            "mentioned_identifiers": mentioned, "definition_locations": locations,
            "candidate_files": candidate_files, "localisation": localisation, "interruption_facts": facts,
            "features": {k: sorted(v) for k, v in features.items()},
            "source_file_count": len(files), "test_file_count": len(tests)}, features


def rank_files(title: str, mentioned: list[str], idx: dict[str, list[tuple[str, int]]], hints: list[str],
               located: list[str]) -> tuple[list[str], dict[str, list[str]]]:
    """Order the candidate source files by evidence, not by the order of the hints.

    A file that defines an identifier named in the bug *title* is the strongest evidence (the title
    names the faulty API); definitions of identifiers from the report body come next (a reproduction
    script also mentions helpers that are not at fault); being a source hint is a smaller bonus.
    Ties keep the hint order, then the order of discovery."""
    title_ids = identifiers_in(title)
    order = list(dict.fromkeys(hints + located))
    score = {f: 0.0 for f in order}
    why: dict[str, list[str]] = {f: [] for f in order}

    def defines(ident: str) -> set[str]:
        keys = {ident, ident.split(".")[-1]} if "." in ident else {ident}
        return {f for k in keys for f, _ in idx.get(k, [])}

    for ident in title_ids:
        for f in sorted(defines(ident)):
            if f not in order:
                order.append(f)
                score[f], why[f] = 0.0, []
            score[f] += 4
            why[f].append(f"defines {ident} (named in the title)")
    for ident in mentioned:
        if ident in title_ids:
            continue
        for f in defines(ident) & set(order):
            score[f] += 1
            why[f].append(f"defines {ident} (mentioned in the report)")
    for f in hints:
        if f in score:
            score[f] += 2
            why[f].append("source hint")
    ranked = sorted(order, key=lambda f: (-score[f], order.index(f)))
    return ranked, {f: why[f] for f in ranked}


def class_excerpt(source: str, names: list[str], max_lines: int = 400, fallback: bool = True) -> str:
    """Source of the classes/functions named in the report (falls back to the head of the file,
    or to "" with ``fallback=False``)."""
    lines = source.splitlines()
    tree = ast.parse(source)
    chunks = []
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and \
                any(n == node.name or n.startswith(node.name + ".") for n in names):
            start = min([node.lineno] + [d.lineno for d in node.decorator_list])
            chunks.append(f"# lines {start}-{node.end_lineno}\n" + "\n".join(lines[start - 1:node.end_lineno]))
    if not chunks:
        return "\n".join(lines[:max_lines]) if fallback else ""
    imports = [l for l in lines[:80] if l.startswith(("import ", "from "))]
    return "\n".join(imports) + "\n\n...\n\n" + "\n\n...\n\n".join(chunks)


def _defs(tree: ast.Module) -> list[ast.AST]:
    return [n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]


def _matches(node: ast.AST, names: list[str]) -> bool:
    """A top-level definition is relevant if it is named (``X`` or ``X.method``) or, for a class, if one of
    its methods is named on its own."""
    for n in names:
        head = n.split(".")[0]
        if head == node.name:
            return True
        if isinstance(node, ast.ClassDef) and "." not in n and any(
                isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef)) and b.name == n for b in node.body):
            return True
    return False


def outline(source: str) -> str:
    """One line per top-level class/function with its line range: what exists in a file not shown whole."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return ""
    return "\n".join(f"#   lines {min([n.lineno] + [d.lineno for d in n.decorator_list])}-{n.end_lineno}: "
                     f"{'class' if isinstance(n, ast.ClassDef) else 'def'} {n.name}" for n in _defs(tree))


def focused_source(source: str, names: list[str], budget: int) -> tuple[str, list[str]]:
    """For a file too large to show whole: its imports, the named definitions verbatim (with line numbers),
    and an outline of everything else. Returns (text, names of the definitions shown)."""
    lines = source.splitlines()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source[:budget] + "\n# ... (truncated)", []
    imports = "\n".join(l for l in lines[:120] if l.startswith(("import ", "from ")))
    head = (f"# FOCUSED VIEW: the file has {len(lines)} lines and is too large to show whole. Shown verbatim:\n"
            f"# the imports and the definitions relevant to the bug. Every other top-level definition:\n"
            f"{outline(source)}\n# Ask for more with need_files: [\"<path>::<ClassOrFunction>\"].\n\n{imports}\n")
    chunks, shown, left = [], [], budget - len(head)
    for node in _defs(tree):
        if not _matches(node, names):
            continue
        start = min([node.lineno] + [d.lineno for d in node.decorator_list])
        text = f"# lines {start}-{node.end_lineno}\n" + "\n".join(lines[start - 1:node.end_lineno])
        if len(text) > left:
            continue
        chunks.append(text)
        shown.append(node.name)
        left -= len(text) + 9
    return head + "\n...\n\n" + "\n\n...\n\n".join(chunks) if chunks else head, shown


CONTEXT_FILES = 3              # source files shown to the model (ranked by ``rank_files``)
CONTEXT_BUDGET = 40_000        # characters of source per prompt


def source_context(ctx: AgentContext, files: list[str], names: list[str], full: bool = False,
                   budget: int = CONTEXT_BUDGET) -> str:
    """Markdown blocks with the relevant source of several files: the definitions named in the
    report (``full``: whole files), the first file falling back to its head. Bounded by ``budget``."""
    blocks, left = [], budget
    for i, f in enumerate(files):
        if not f or not ctx.sandbox.exists(f) or left <= 0:
            continue
        src = ctx.sandbox.read(f)
        try:
            text = src if full else class_excerpt(src, names, fallback=(i == 0))
        except SyntaxError:
            text = src if i == 0 else ""
        if not text.strip():
            continue
        truncated = len(text) > left
        if truncated:
            text = text[:left] + "\n# ... (truncated)"
        left -= len(text)
        label = " (full content)" if full and not truncated else (" (truncated)" if truncated else "")
        blocks.append(f"### `{f}`{label}\n```python\n{text}\n```")
    return "\n\n".join(blocks) or "(not located)"


ANALYSIS_PROMPT = """{skills}

# Task
Analyse the following bug report about the repository `{project}` (snapshot of revision {revision}).

## Bug report
### {title}
{report}

## Static analysis performed by the framework (facts)
- Async framework imports in source files: {fw}
- Test infrastructure: {infra}
- Interruption-relevant facts:
{facts}

## Relevant source
{source}

# Output
Return ONE JSON object in a ```json block with these keys:
- "trigger": one of cancellation | timeout | exception | early-close | disconnect
- "timing": one of before | during | during-cleanup
- "resource": the resource whose lifecycle is broken (short phrase)
- "consequences": list from resource-released | state-consistent | cancellation-propagated | original-exception-preserved | no-hang (the invariants violated or at risk)
- "invariants": list of concrete, testable invariant statements for this component
- "suspected_locations": list of {{"file": ..., "function": "Class.method", "reason": ...}}
- "observable_state": how a test can observe the invariant through the public API
- "facts": list of facts you verified in the code shown
- "hypotheses": list of hypotheses that still need confirmation by running a test
- "summary": two sentences
"""


def run_analysis(ctx: AgentContext) -> dict[str, Any]:
    static, features = static_analysis(ctx)
    ctx.features = features
    ctx.save("analysis/static.json", static)
    ctx.log.info(f"static analysis: frameworks={static['features']['frameworks']}, "
                 f"candidate files={static['candidate_files']}", "analyze")
    sel = ctx.select_skills("analysis")
    main_file = static["candidate_files"][0] if static["candidate_files"] else None
    context_files = static["candidate_files"][:CONTEXT_FILES]
    source = source_context(ctx, context_files, static["mentioned_identifiers"]) if main_file else "(not located)"
    prompt = ANALYSIS_PROMPT.format(
        skills=sel.prompt(), project=ctx.task.project, revision=ctx.task.revision[:12],
        title=ctx.task.bug_title, report=ctx.task.bug_report,
        fw=static["framework_imports"], infra=", ".join(static["test_infrastructure"]) or "unknown",
        facts="\n".join(f"  - {f}" for f in static["interruption_facts"]) or "  - (none)",
        source=source)
    analysis = extract_json(ctx.ask("analysis", prompt))
    # the model's view of the interruption type refines the features used for later selections
    if analysis.get("trigger"):
        ctx.features["interruption_types"] = set(ctx.features["interruption_types"]) | {analysis["trigger"]}
    ctx.save("analysis/model.json", analysis)
    return {"static": static, "model": analysis, "main_file": main_file, "context_files": context_files}
