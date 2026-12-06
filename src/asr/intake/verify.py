"""Historical mode, step 2: verify a candidate fix by real execution and derive its hidden oracle.

Test transplantation:
  * buggy revision := first parent of the fix commit;
  * every test-side file the fix added/modified/deleted/renamed is applied to a snapshot of the
    buggy revision (so new fixtures and helpers come along);
  * the changed test modules run on the fixed revision and on buggy+transplanted tests;
  * fail-to-pass tests (pass on fix, fail on buggy) are re-run ``reruns`` times on both sides;
  * each stable fail-to-pass test is classified by *why* it fails on the buggy revision:
    a bug signal (assertion / exception / timeout) or an API change (ImportError, missing
    attribute, unexpected keyword, ...), which indicates a feature rather than a bug fix.

Verdicts: verified | verified-with-warnings | rejected (reason) | inconclusive (buggy run timed out)
| environment-failure (reason) | blocked (environment blocker not accepted, nothing executed).
Execution logs stay in the git-ignored workspace; the returned record holds the summary.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from asr.config import Environment
from asr.execution import PytestRunner, make_executor
from asr.execution.pytest_runner import PytestRun
from asr.intake.mining import is_source_file, is_test_file, is_test_module, mutation_relevance
from asr.mutation.scope import changed_functions
from asr.util import git, now_iso, run
from asr.workspace.mirror import Mirror
from asr.workspace.sandbox import Sandbox, create_sandbox, remove_tree
from asr.paths import layout

_API_CHANGE = re.compile(
    r"(ImportError|ModuleNotFoundError|cannot import name|AttributeError: .*has no attribute|"
    r"unexpected keyword argument|positional argument|NameError|fixture '.*' not found)")


def portable_path(path: Path) -> str:
    """Verification records are versioned: never store absolute local paths (they contain the
    user's home directory). Paths are given relative to the framework root or the workspace."""
    p = Path(path).resolve()
    for base, prefix in ((layout().root, ""), (layout().workspace, "<workspace>/")):
        try:
            return prefix + p.relative_to(Path(base).resolve()).as_posix()
        except ValueError:
            continue
    return p.name


def first_parent(mirror: Mirror, sha: str) -> str:
    return git("--git-dir", str(mirror.path), "rev-parse", f"{sha}^1").strip()


def name_status(mirror: Mirror, a: str, b: str) -> list[tuple[str, str | None, str | None]]:
    """(status, old_path, new_path) with rename detection."""
    out = git("-c", "core.quotepath=false", "--git-dir", str(mirror.path), "diff", "--name-status", "-M", a, b)
    res = []
    for line in out.splitlines():
        parts = line.split("\t")
        st = parts[0][:1]
        if st == "R" and len(parts) == 3:
            res.append(("R", parts[1], parts[2]))
        elif st == "A":
            res.append(("A", None, parts[1]))
        elif st == "D":
            res.append(("D", parts[1], None))
        elif len(parts) >= 2:
            res.append((st, parts[1], parts[1]))
    return res


def blob(mirror: Mirror, rev: str, path: str) -> bytes:
    proc = run(["git", "--git-dir", str(mirror.path), "show", f"{rev}:{path}"], text=False)
    if proc.returncode != 0:
        raise RuntimeError(f"cannot read {path} at {rev[:12]}")
    return proc.stdout


def transplant_tests(mirror: Mirror, fix: str, changes, target: Sandbox) -> list[str]:
    """Apply the fix's test-side changes to ``target``. Returns the paths written or deleted."""
    touched = []
    for st, old, new in changes:
        if old and st in ("D", "R"):
            target.file(old).unlink(missing_ok=True)
            touched.append(old)
        if new and st != "D":
            p = target.file(new)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(blob(mirror, fix, new))
            touched.append(new)
    return touched


def classify_failure(kind: str | None, message: str) -> str:
    first = (message or "").strip()
    if _API_CHANGE.search(first[:600]):
        return "api-change"
    return f"bug-signal:{kind or 'unknown'}"


def base_id(nodeid: str) -> str:
    return nodeid.split("[", 1)[0]


def _outcomes(runs: list[PytestRun]) -> dict[str, list[str]]:
    res: dict[str, list[str]] = {}
    for r in runs:
        for nid, o in r.outcome_map().items():
            res.setdefault(nid, []).append(o)
    return res


def verify_fix(mirror: Mirror, environment: Environment, fix: str, work_root: Path, reruns: int = 3,
               log=None, profile: dict[str, Any] | None = None,
               blockers: list[dict[str, str]] | None = None) -> dict[str, Any]:
    say = log or (lambda m: None)
    sha = mirror.resolve(fix)
    parent = first_parent(mirror, sha)
    changes = name_status(mirror, parent, sha)
    test_changes = [c for c in changes if is_test_file(c[2] or c[1] or "")]
    src_changes = [c for c in changes if is_source_file(c[2] or c[1] or "")]
    modules = sorted({c[2] for c in test_changes if c[2] and c[0] != "D" and is_test_module(c[2])})
    support = sorted({c[2] for c in test_changes if c[2] and c[0] != "D" and not is_test_module(c[2])})
    rec: dict[str, Any] = {
        "fix_revision": sha, "buggy_revision": parent, "started": now_iso(), "reruns": reruns,
        "environment": {k: v for k, v in environment.__dict__.items()},
        "changed_files": [{"status": s, "old": o, "new": n} for s, o, n in changes],
        "test_modules": modules, "test_support_files": support,
        "source_files": [c[2] or c[1] for c in src_changes],
    }
    if profile:
        rec["environment_profile"] = profile

    def finish(verdict: str, reason: str, **extra) -> dict[str, Any]:
        rec.update(verdict=verdict, reason=reason, finished=now_iso(), **extra)
        say(f"verdict: {verdict} - {reason}")
        return rec

    # static part: fix scope and mutation relevance (no execution needed)
    scope = {}
    for s, o, n in src_changes:
        if n and s != "D":
            old = git("--git-dir", str(mirror.path), "show", f"{parent}:{o}", check=False) if o else ""
            new = git("--git-dir", str(mirror.path), "show", f"{sha}:{n}", check=False)
            try:
                scope[n] = sorted(changed_functions(old, new))
            except SyntaxError:
                scope[n] = []
    rec["fix_scope"] = scope
    rec["mutants"] = mutation_relevance(mirror, parent, sha, list(scope))
    if not modules:
        return finish("rejected", "no-test-modules: the fix changes no test module that could serve as oracle")
    if blockers:
        return finish("blocked", "environment blocker(s) not accepted for this repository: "
                      + "; ".join(f"{b['kind']}: {b['detail']}" for b in blockers)
                      + " (accept with: asr repo add <url> --accept-blocker <kind>)", blockers=blockers)

    root = Path(work_root)
    remove_tree(root)
    (root / "sandboxes").mkdir(parents=True)
    rec["log_dir"] = portable_path(root / "executions")
    say(f"snapshots: fixed {sha[:12]}, buggy {parent[:12]} + transplanted tests ({len(test_changes)} file(s))")
    fixed = create_sandbox(mirror, sha, root / "sandboxes" / "fixed")
    buggy = create_sandbox(mirror, parent, root / "sandboxes" / "buggy")
    rec["transplanted"] = transplant_tests(mirror, sha, test_changes, buggy)
    executor = make_executor(environment)
    info = executor.prepare(log=say)
    rec["executor"] = {k: (Path(v).name if k == "python" else v) for k, v in info.items() if k != "dockerfile"}
    runner = PytestRunner(executor, root / "executions", log=say)
    try:
        f0 = runner.run(fixed.path, modules, "fixed-full")
        b0 = runner.run(buggy.path, modules, "buggy-full")
        rec["full_runs"] = {"fixed": f0.brief(), "buggy": b0.brief()}
        if f0.status in ("collection-error", "error", "no-tests", "timeout"):
            return finish("environment-failure",
                          f"the changed test modules do not run on the FIXED revision ({f0.status}); "
                          f"environment or test configuration problem", output_tail=f0.output_tail[-3000:])
        if b0.status == "timeout":
            # no JUnit report: per-test outcomes are unknown. A hang may itself be the bug, so this is
            # neither a rejection nor a verification.
            return finish("inconclusive", f"buggy-timeout: the changed test modules exceeded the overall timeout "
                          f"({environment.timeout_seconds}s) on the buggy revision, possibly a hang; per-test "
                          "results are unavailable (re-verify with per-test timeouts or a longer limit)",
                          output_tail=b0.output_tail[-3000:])
        if b0.status == "collection-error":
            return finish("rejected", "buggy-collection-error: the transplanted tests cannot even be collected on "
                          "the buggy revision (most likely they import API introduced by the fix)",
                          output_tail=b0.output_tail[-3000:])
        fmap, bmap = f0.outcome_map(), b0.outcome_map()
        f2p = sorted(n for n, o in fmap.items() if o == "passed" and bmap.get(n) in ("failed", "error"))
        rec["counts"] = {"tests_in_changed_modules": len(fmap), "fail_to_pass": len(f2p),
                         "pass_to_pass": sum(1 for n, o in fmap.items() if o == "passed" and bmap.get(n) == "passed"),
                         "fail_on_fixed": sum(1 for o in fmap.values() if o in ("failed", "error")),
                         "skipped_on_fixed": sum(1 for o in fmap.values() if o == "skipped")}
        if not f2p:
            return finish("rejected", "no-fail-to-pass: no test passes on the fix and fails on the buggy revision")
        fixed_runs = [f0] + runner.run_repeated(fixed.path, f2p, "fixed-f2p", max(reruns - 1, 0))
        buggy_runs = [b0] + runner.run_repeated(buggy.path, f2p, "buggy-f2p", max(reruns - 1, 0))
    finally:
        remove_tree(root / "sandboxes")

    fo, bo = _outcomes(fixed_runs), _outcomes(buggy_runs)
    first_failure = {o.nodeid: o for o in b0.outcomes}
    nodes = []
    for n in f2p:
        stable = all(x == "passed" for x in fo.get(n, [])) and len(fo.get(n, [])) == len(fixed_runs) and \
            all(x in ("failed", "error") for x in bo.get(n, [])) and len(bo.get(n, [])) == len(buggy_runs)
        o = first_failure.get(n)
        category = classify_failure(o.kind if o else None, o.message if o else "") if stable else "flaky"
        nodes.append({"nodeid": n, "fixed": fo.get(n, []), "buggy": bo.get(n, []), "stable": stable,
                      "category": category, "buggy_kind": o.kind if o else None,
                      "buggy_message": (o.message if o else "").strip().splitlines()[0][:300] if o and o.message else ""})
    rec["fail_to_pass"] = nodes
    good = [x for x in nodes if x["category"].startswith("bug-signal")]
    api = [x for x in nodes if x["category"] == "api-change"]
    # hidden tests are given at the granularity of the test function (all parametrisations run)
    bases = sorted({base_id(x["nodeid"]) for x in good})
    excluded = [b for b in bases if any(base_id(n) == b and o != "passed" for n, o in fmap.items())]
    hidden = [b for b in bases if b not in excluded]
    rec["hidden_tests"] = hidden
    rec["hidden_tests_excluded"] = [{"test": b, "reason": "a parametrisation does not pass on the fix"} for b in excluded]
    files = sorted({h.split("::", 1)[0] for h in hidden})
    rec["hidden_test_files"] = files + [s for s in support if s.endswith(".py") and s not in files]
    if hidden and not api:
        return finish("verified", f"{len(hidden)} hidden test(s) fail on buggy and pass on the fix in all "
                      f"{reruns} runs, for a bug-related reason")
    if hidden:
        return finish("verified-with-warnings", f"{len(hidden)} hidden test(s) verified; {len(api)} other "
                      "fail-to-pass test(s) fail on buggy only because of API changes (excluded)")
    if api and len(api) == len([x for x in nodes if x["stable"]]):
        return finish("rejected", "api-change: tests fail on the buggy revision only because they use API "
                      "introduced by the commit (feature, not a bug fix)")
    return finish("rejected", "flaky: no fail-to-pass test is stable across reruns")


# --- exploratory mode (phase F6): no fix, so only the environment can be verified -------------------------
def check_environment(mirror: Mirror, environment: Environment, revision: str, tests: list[str], work_root: Path,
                      log=None, profile: dict[str, Any] | None = None,
                      blockers: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Run the reference test modules of an exploratory task at ``revision`` once.

    Verdicts: environment-ok (the modules run; pre-existing failures are reported) |
    environment-failure (collection error, error, timeout) | no-tests (nothing to run; the
    environment is unverified) | blocked (environment blocker not accepted)."""
    say = log or (lambda m: None)
    sha = mirror.resolve(revision)
    rec: dict[str, Any] = {"revision": sha, "started": now_iso(), "tests": tests,
                           "environment": {k: v for k, v in environment.__dict__.items()}}
    if profile:
        rec["environment_profile"] = profile

    def finish(verdict: str, reason: str, **extra) -> dict[str, Any]:
        rec.update(verdict=verdict, reason=reason, finished=now_iso(), **extra)
        say(f"verdict: {verdict} - {reason}")
        return rec

    if blockers:
        return finish("blocked", "environment blocker(s) not accepted for this repository: "
                      + "; ".join(f"{b['kind']}: {b['detail']}" for b in blockers), blockers=blockers)
    if not tests:
        return finish("no-tests", "no reference test module for the suspected file; the environment is unverified "
                      "and the run's regression check will be skipped")
    root = Path(work_root)
    remove_tree(root)
    (root / "sandboxes").mkdir(parents=True)
    rec["log_dir"] = portable_path(root / "executions")
    sb = create_sandbox(mirror, sha, root / "sandboxes" / "scanned")
    executor = make_executor(environment)
    info = executor.prepare(log=say)
    rec["executor"] = {k: (Path(v).name if k == "python" else v) for k, v in info.items() if k != "dockerfile"}
    try:
        r = PytestRunner(executor, root / "executions", log=say).run(sb.path, tests, "baseline")
    finally:
        remove_tree(root / "sandboxes")
    rec["baseline"] = r.brief()
    rec["counts"] = r.counts
    rec["failing_before"] = sorted(o.nodeid for o in r.outcomes if o.outcome in ("failed", "error"))[:50]
    if r.status in ("collection-error", "error", "no-tests", "timeout"):
        return finish("environment-failure", f"the reference test modules do not run at the scanned revision "
                      f"({r.status})", output_tail=r.output_tail[-3000:])
    if rec["failing_before"]:
        return finish("environment-ok", f"reference tests run; {len(rec['failing_before'])} already fail at the "
                      "scanned revision (pre-existing failures)")
    return finish("environment-ok", f"reference tests run and pass ({r.brief()})")
