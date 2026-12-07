"""Stage: diagnose the run - why it ended where it ended - from the agent's own records.

Runs after every agent run, successful or not, and needs no model call. It reads only what the
agent itself produced (stage records, execution results, the model's answers); it never sees the
hidden oracle, so it is safe for held-out tasks. The curator-side ``asr.evaluation.corroboration``
later confirms or refutes its hypotheses against the hidden evaluation.

Every finding says how much it can be trusted:

* ``observed``   - a fact read off the records (e.g. "no repair attempt proposed an edit");
* ``hypothesis`` - an inferred cause (e.g. "the repaired code fails exactly like the buggy code, so
  the test may fail for a reason the repair cannot influence");
* ``model_claim`` (flag) - the evidence is the model's own statement, not a measurement.

Findings carry the pipeline ``stage`` whose skills are responsible, so lesson extraction can route
them to the skills that were actually used in that stage.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

DIAGNOSIS_VERSION = 1
SEVERITIES = ("blocking", "warning", "info")
_STAGE_ORDER = ["prepare", "analysis", "strategy", "test-generation", "repair", "improvement", "regression", "review"]


def _finding(code: str, category: str, stage: str, status: str, severity: str, summary: str,
             evidence: list[str], suggestion: str = "", model_claim: bool = False) -> dict[str, Any]:
    assert status in ("observed", "hypothesis") and severity in SEVERITIES
    return {"code": code, "category": category, "stage": stage, "status": status, "severity": severity,
            "summary": summary, "evidence": [e[:400] for e in evidence[:8]], "suggestion": suggestion,
            "model_claim": model_claim}


def _is_test_frame(frame: str, test_path: str | None) -> bool:
    path = frame.rsplit(":", 1)[0].replace("\\", "/")
    return path.endswith(test_path) if test_path else path.rsplit("/", 1)[-1].startswith("test_")


def failure_signature(run: dict[str, Any], test_path: str | None = None) -> set[tuple]:
    """How a test run failed: per failing test its kind, exception types and the last test-file frame."""
    sig = set()
    for o in run.get("outcomes", []) or []:
        if o.get("outcome") in ("failed", "error"):
            frames = [f for f in o.get("frames", []) or [] if _is_test_frame(f, test_path)]
            types = tuple(sorted(set(o.get("exception_types") or [])))
            sig.add((o.get("nodeid"), o.get("kind"), types, frames[-1] if frames else None))
    return sig


def _first(text: str | None, n: int = 200) -> str:
    return (text or "").strip().splitlines()[0][:n] if (text or "").strip() else ""


def _test_generation(agent: dict, outcome: dict, test_path: str | None) -> list[dict]:
    tg = agent.get("test_generation") or {}
    attempts = tg.get("attempts") or []
    if not attempts:
        return []
    out = []
    rejected = [a for a in attempts if not a.get("accepted")]
    classes: dict[str, list[str]] = {}
    for a in rejected:
        r = a.get("reason") or ""
        if "not because the invariant is violated" in r:
            key = "test-invalid-failure"
        elif "error in the test itself" in r or "could not be collected" in r:
            key = "test-self-error"
        elif "PASSED on the buggy code" in r:
            key = "test-passes-on-buggy"
        elif r.startswith("flaky"):
            key = "test-flaky"
        else:
            key = "test-rejected-other"
        classes.setdefault(key, []).append(f"attempt {a.get('attempt')}{' (revision)' if a.get('revision') else ''}: {r}")
    texts = {
        "test-invalid-failure": ("invalid-test", "A generated test failed for a reason other than the expected invariant "
                                 "(setup/teardown error, unpredicted exception, unrelated assertion) and was rejected",
                                 "State the invariant in an assertion with a message naming it; keep setup and "
                                 "teardown free of failure modes (close resources after the code under test is done)."),
        "test-self-error": ("test-generation", "A generated test was broken in itself (import, name, collection or fixture error)",
                            "Check imports and fixtures against the repository's conventions before writing the test."),
        "test-passes-on-buggy": ("strategy", "A generated test passed on the buggy code - the interruption did not hit the "
                                 "faulty window", "Inject the interruption deterministically at the await point named by the analysis."),
        "test-flaky": ("test-generation", "A generated test was flaky on the buggy code",
                       "Replace timing-based synchronisation with events/checkpoints."),
        "test-rejected-other": ("test-generation", "A generated test was rejected", ""),
    }
    for key, ev in classes.items():
        cat, summary, suggestion = texts[key]
        severity = "blocking" if not outcome.get("test_reproduces_bug") else "warning"
        out.append(_finding(key, cat, "strategy" if key == "test-passes-on-buggy" else "test-generation", "observed",
                            severity, f"{summary} ({len(ev)} of {len(attempts)} attempt(s))", ev, suggestion))
    if not outcome.get("test_reproduces_bug") and classes.keys() == {"test-passes-on-buggy"}:
        out.append(_finding("bug-not-triggered", "strategy", "strategy", "hypothesis", "blocking",
                            "Every test passed on the buggy code: the chosen strategy probably never reaches the faulty "
                            "interruption window (or the bug is not present at this revision)",
                            [f"strategy: {(agent.get('strategy') or {}).get('choice', {}).get('strategy')}"],
                            "Choose a strategy that interrupts exactly at the suspected await point."))
    accepted = [a for a in attempts if a.get("accepted")]
    if accepted:
        runs = accepted[-1].get("runs") or []
        kinds = Counter(o.get("kind") for o in (runs[0].get("outcomes") if runs else []) or []
                        if o.get("outcome") in ("failed", "error"))
        if kinds and "assertion" not in kinds and "timeout" not in kinds:
            out.append(_finding("test-exception-only", "invalid-test", "test-generation", "hypothesis", "warning",
                                "The accepted test reproduces the bug only through an escaping exception, not through an "
                                "invariant assertion; it may also fail on a correct fix",
                                [f"failure kinds on the buggy code: {dict(kinds)}"],
                                "Catch the expected exception with pytest.raises and assert the invariant explicitly."))
    return out


def _localisation(agent: dict) -> list[dict]:
    an = agent.get("analysis") or {}
    static, model = an.get("static") or {}, an.get("model") or {}
    context = an.get("context_files") or ([an["main_file"]] if an.get("main_file") else [])
    out = []
    if not context:
        out.append(_finding("localisation-none", "localisation", "analysis", "observed", "warning",
                            "No source file could be located for the bug report", [f"candidate files: {static.get('candidate_files')}"],
                            "Add source hints to the task or name the faulty API in the bug title."))
        return out
    why = (static.get("localisation") or {}).get(context[0], [])
    if why and not any("named in the title" in w for w in why):
        out.append(_finding("localisation-weak-evidence", "localisation", "analysis", "hypothesis", "info",
                            "The primary file was chosen without a definition of an API named in the bug title",
                            [f"{context[0]}: {', '.join(why)}"], "Name the faulty API in the title, or add precise source hints."))
    suspected = [str(l.get("file")) for l in model.get("suspected_locations") or [] if isinstance(l, dict) and l.get("file")]
    outside = [f for f in dict.fromkeys(suspected) if f not in context]
    if outside:
        out.append(_finding("localisation-model-disagrees", "localisation", "analysis", "observed", "warning",
                            "The model suspects files that were not part of the source context",
                            [f"suspected: {outside}", f"context: {context}"],
                            "Rank files the model suspects into the context (second analysis round)."))
    rp = agent.get("repair") or {}
    provided = [f for r in rp.get("file_requests") or [] for f in r.get("provided") or []]
    if provided:
        out.append(_finding("localisation-context-incomplete", "localisation", "analysis", "observed", "warning",
                            "The repair needed source files that the analysis did not provide",
                            [f"requested and provided: {provided}", f"initial context: {context}"],
                            "Include callers/callees of the suspected functions in the context."))
    changed = [f for f in rp.get("changed_files") or [] if f not in context]
    if rp.get("accepted") and changed:
        out.append(_finding("repair-outside-context", "localisation", "analysis", "observed", "info",
                            "The validated repair changed files outside the initial context", [f"changed: {changed}"]))
    return out


def _repair(agent: dict, outcome: dict, test_path: str | None) -> list[dict]:
    rp = agent.get("repair") or {}
    attempts = rp.get("attempts") or []
    if not attempts and not rp:
        return []
    out = []
    if outcome.get("test_reproduces_bug") and not rp.get("accepted"):
        out.append(_finding("repair-not-validated", "repair", "repair", "observed", "blocking",
                            f"No repair made the generated test pass ({len(attempts)} attempt(s))",
                            [f"attempt {a['attempt']}: {a.get('problem')}" for a in attempts]))
    no_edits = [a for a in attempts if not a.get("edits")]
    if no_edits:
        out.append(_finding("repair-no-edits", "repair", "repair", "observed", "warning" if rp.get("accepted") else "blocking",
                            f"{len(no_edits)} repair attempt(s) proposed no edit",
                            [f"attempt {a['attempt']}: {_first(a.get('rationale')) or a.get('problem')}" for a in no_edits],
                            "If the model cannot see the faulty code, give it the right file; if it blames the test, revise the test."))
    mismatch = [a for a in attempts if str(a.get("problem") or "").startswith("edit could not be applied")]
    if mismatch:
        out.append(_finding("repair-edit-mismatch", "repair", "repair", "observed", "warning",
                            f"{len(mismatch)} repair attempt(s) used search text that does not occur exactly once",
                            [f"attempt {a['attempt']}: {a['problem']}" for a in mismatch],
                            "Copy search text verbatim from the shown source, including indentation."))
    syntax = [a for a in attempts if str(a.get("problem") or "").startswith("syntax error")]
    if syntax:
        out.append(_finding("repair-syntax-error", "repair", "repair", "observed", "warning",
                            f"{len(syntax)} repair attempt(s) produced code that does not compile",
                            [f"attempt {a['attempt']}: {a['problem']}" for a in syntax]))
    # the repaired code fails the test exactly like the buggy code
    tg = agent.get("test_generation") or {}
    accepted = [a for a in tg.get("attempts") or [] if a.get("accepted")]
    buggy_sig = failure_signature((accepted[-1].get("runs") or [{}])[0], test_path) if accepted else set()
    same = []
    for a in attempts:
        runs = a.get("runs") or []
        if a.get("executed") and runs and runs[0].get("status") != "pass" and buggy_sig:
            if failure_signature(runs[0], test_path) == buggy_sig:
                same.append(a)
    if same:
        sig = sorted(buggy_sig, key=str)[0]
        out.append(_finding("repair-same-failure", "invalid-test", "test-generation", "hypothesis", "warning",
                            "The repaired code fails the test exactly like the buggy code (same tests, exception types "
                            "and test line): either the edits do not reach the failing path, or the test fails for a "
                            "reason no library repair can influence",
                            [f"attempts {[a['attempt'] for a in same]}; signature: {sig[1]} {list(sig[2])} at {sig[3]}"],
                            "Check whether the failing line is part of the test's setup/teardown before repairing again."))
    claims = [a.get("test_problem") for a in attempts if a.get("test_problem")]
    if rp.get("test_suspect") or claims:
        out.append(_finding("repair-blames-test", "invalid-test", "test-generation", "hypothesis", "warning",
                            "The repair model states that the test does not demonstrate the bug",
                            [f"model: {c}" for c in dict.fromkeys(claims or [rp.get("test_suspect")])],
                            "Revise the test (bounded by max_test_revisions) and re-check its failure origin.",
                            model_claim=True))
    for rev in agent.get("test_revision") or []:
        out.append(_finding("test-revised", "invalid-test", "test-generation", "observed", "info",
                            f"The test was revised after the repair stage reported a problem; revision "
                            f"{'accepted' if rev.get('accepted') else 'rejected'}",
                            [f"problem: {_first(rev.get('problem'), 300)}"]
                            + [f"revision attempt {a.get('attempt')}: {a.get('reason')}" for a in rev.get("attempts") or []]))
    return out


def _improvement(agent: dict) -> list[dict]:
    im = agent.get("improvement") or {}
    if not im:
        return []
    out = []
    survivors = [r for r in im.get("final_results") or [] if r.get("status") == "survived"]
    if survivors:
        ops = Counter(r.get("operator") for r in survivors)
        out.append(_finding("mutants-survive", "mutation", "improvement", "observed", "info",
                            f"{len(survivors)} mutant(s) of the repaired code survive the final test",
                            [f"{r.get('id')} {r.get('operator')} in {r.get('function')}: {r.get('note') or ''}".strip()
                             for r in survivors], f"Operators: {dict(ops)}"))
    rejected = [h for h in im.get("history") or [] if h.get("event") == "rejected"]
    if rejected:
        out.append(_finding("refinement-rejected", "mutation", "improvement", "observed", "info",
                            f"{len(rejected)} proposed test refinement(s) were rejected",
                            ["; ".join(h.get("reasons") or []) for h in rejected]))
    return out


def _efficiency(executions: list[dict]) -> dict[str, Any]:
    by: dict[str, dict[str, float]] = {}
    for e in executions or []:
        group = re.sub(r"-a\d+|-it\d+|#\d+|-\d+$", "", e.get("label", "?")).split("-")[0]
        g = by.setdefault(group, {"runs": 0, "seconds": 0.0})
        g["runs"] += 1
        g["seconds"] = round(g["seconds"] + float(e.get("seconds") or 0), 1)
    return {"executions": len(executions or []), "seconds": round(sum(g["seconds"] for g in by.values()), 1),
            "by_group": by}


def diagnose(record: dict[str, Any], executions: list[dict] | None = None,
             test_path: str | None = None) -> dict[str, Any]:
    """Deterministic diagnosis of one run record (agent side; no oracle)."""
    agent, outcome = record.get("agent") or {}, record.get("outcome") or {}
    test_path = test_path or (agent.get("test_generation") or {}).get("path")
    findings: list[dict] = []
    if record.get("status") == "error":
        err = record.get("error") or ""
        env = re.search(r"docker|image|pip|network|permission|executor|timed? ?out|No such file", err, re.I)
        findings.append(_finding("pipeline-error", "environment" if env else "framework",
                                 "prepare" if not agent else "review", "observed", "blocking",
                                 "The run stopped with an error", [_first(err, 400)]))
    findings += _localisation(agent) if agent.get("analysis") else []
    findings += _test_generation(agent, outcome, test_path)
    findings += _repair(agent, outcome, test_path)
    findings += _improvement(agent)
    rg = agent.get("regression") or {}
    if rg.get("status") not in (None, "clean", "skipped"):
        findings.append(_finding("regression-failures", "regression", "review", "observed", "warning",
                                 f"Regression validation: {rg.get('status')}",
                                 [f"confirmed regressions: {rg.get('confirmed_regressions')}"]))
    rank = {s: i for i, s in enumerate(SEVERITIES)}
    findings.sort(key=lambda f: (rank[f["severity"]], _STAGE_ORDER.index(f["stage"]) if f["stage"] in _STAGE_ORDER else 99))
    blocking = [f for f in findings if f["severity"] == "blocking"]
    hypotheses = [f["code"] for f in findings if f["status"] == "hypothesis"]
    an = agent.get("analysis") or {}
    return {
        "version": DIAGNOSIS_VERSION,
        "outcome": {"status": record.get("status"), "stop_reason": record.get("stop_reason"),
                    "test_reproduces_bug": outcome.get("test_reproduces_bug"),
                    "repair_validated": outcome.get("repair_validated")},
        "primary": blocking[0]["code"] if blocking else None,
        "hypotheses": hypotheses,
        "context_files": an.get("context_files") or ([an["main_file"]] if an.get("main_file") else []),
        "findings": findings,
        "efficiency": _efficiency(executions if executions is not None else record.get("executions") or []),
    }
