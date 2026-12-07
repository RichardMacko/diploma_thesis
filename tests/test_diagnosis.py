"""P1: diagnosis of unsuccessful runs, corroboration by the hidden evaluation, evidence-graded lessons.

The records below mirror the shape of run 20261206T220504Z-anyio-c237c32 with neutral names: the
analysis showed the wrong file, the accepted test failed only through an unrelated exception, every
repair attempt returned no edit, and the hidden evaluation found that the test fails on the fix."""
import shutil
from pathlib import Path

import pytest

from asr.agent.diagnosis import diagnose, failure_signature
from asr.evaluation.corroboration import corroborate
from asr.records import render_diagnosis, render_report, summarize_evaluation
from asr.skills.evolution import candidate_lessons, extract_lessons, lesson_summary, load_lesson, propose
from asr.util import write_json

ROOT = Path(__file__).resolve().parents[1]
TP = "tests/test_asr_generated.py"


def run_out(status="fail", kind="exception", types=("ExceptionGroup", "ClosedResourceError"), line=85):
    return {"status": status, "outcomes": [{"nodeid": f"{TP}::test_x", "outcome": "failed", "kind": kind,
                                            "exception_types": list(types),
                                            "frames": [f"{TP}:147", f"{TP}:{line}", "src/lib/_impl.py:871"]}]}


def record(repair_attempts=None, test_problem=None, status="agent-incomplete"):
    attempts = repair_attempts if repair_attempts is not None else [
        {"attempt": i, "edits": [], "rationale": "the defect is not in the file I was given", "executed": False,
         "problem": "no edits were proposed", "test_problem": test_problem, "runs": []} for i in (1, 2, 3)]
    return {
        "run_id": "r-diag", "status": status, "stop_reason": "no repair made the generated test pass",
        "task": {"id": "t", "split": "development"},
        "skills": [{"name": "invariant-test-generation", "version": "1.0.0"},
                   {"name": "interruption-safety-repair-patterns", "version": "1.0.0"},
                   {"name": "interruption-safety-analysis", "version": "1.0.0"}],
        "skill_selection": {"test-generation": {"selected": [{"name": "deterministic-interruption-injection", "version": "1.0.0"},
                                                             {"name": "invariant-test-generation", "version": "1.0.0"}]}},
        "outcome": {"test_reproduces_bug": True, "repair_validated": False},
        "agent": {
            "analysis": {"main_file": "src/lib/_eventloop.py", "context_files": ["src/lib/_eventloop.py"],
                         "static": {"candidate_files": ["src/lib/_eventloop.py"],
                                    "localisation": {"src/lib/_eventloop.py": ["source hint"]}},
                         "model": {"suspected_locations": [{"file": "src/lib/_sockets.py", "function": "connect"}]}},
            "test_generation": {"path": TP, "attempts": [{"attempt": 1, "accepted": True, "reason": "ok",
                                                          "runs": [run_out()]}]},
            "repair": {"accepted": False, "attempts": attempts, "test_suspect": test_problem,
                       "changed_files": [], "file_requests": []},
        },
    }


EVAL_FAILS_ON_FIXED = {
    "hidden_tests_on_buggy": {"oracle_valid": True},
    "agent_test": {"verdict": "fails-on-fixed", "on_buggy": ["fail"], "on_fixed": ["fail"],
                   "fixed_failures": [{"nodeid": f"{TP}::test_x", "kind": "exception",
                                       "message": "ClosedResourceError() [single exception in ExceptionGroup]"}]},
    "upstream_changed_files": ["src/lib/_sockets.py", "tests/test_sockets.py"],
    "upstream_mutation": {"agent_test": {"summary": {"killed": 7, "survived": 0, "score": 1.0},
                                         "results": [{"id": "U1", "status": "killed", "operator": "remove-shield",
                                                      "function": "connect"}]}},
}


def codes(d):
    return {f["code"]: f for f in d["findings"]}


# -- diagnosis (agent side) ---------------------------------------------------------------------------------

def test_diagnosis_of_the_c237c32_shaped_run():
    d = diagnose(record())
    c = codes(d)
    assert d["primary"] == "repair-not-validated"
    assert c["repair-no-edits"]["status"] == "observed" and c["repair-no-edits"]["severity"] == "blocking"
    assert "not in the file I was given" in c["repair-no-edits"]["evidence"][0]
    assert c["localisation-model-disagrees"]["status"] == "observed"
    assert c["localisation-weak-evidence"]["status"] == "hypothesis"
    assert c["test-exception-only"]["status"] == "hypothesis"
    assert set(d["hypotheses"]) >= {"test-exception-only", "localisation-weak-evidence"}
    assert d["context_files"] == ["src/lib/_eventloop.py"]


def test_model_claims_are_marked_and_kept_as_hypotheses():
    d = diagnose(record(test_problem="the test closes its own listener in teardown"))
    f = codes(d)["repair-blames-test"]
    assert f["model_claim"] and f["status"] == "hypothesis" and "closes its own listener" in f["evidence"][0]


def test_repaired_code_failing_like_the_buggy_code_is_flagged():
    executed = [{"attempt": 1, "edits": [{"file": "src/lib/_sockets.py"}], "executed": True,
                 "problem": "the reproducing test does not pass reliably", "runs": [run_out()]},
                {"attempt": 2, "edits": [{"file": "src/lib/_sockets.py"}], "executed": True,
                 "problem": "the reproducing test does not pass reliably",
                 "runs": [run_out(kind="assertion", types=("AssertionError",), line=99)]}]
    f = codes(diagnose(record(executed)))["repair-same-failure"]
    assert f["status"] == "hypothesis" and "attempts [1]" in f["evidence"][0]
    assert failure_signature(run_out(), TP) != failure_signature(run_out(line=99), TP)


def test_unreproduced_bug_and_error_runs_are_diagnosed():
    r = record()
    r["outcome"] = {"test_reproduces_bug": False}
    r["agent"].pop("repair")
    r["agent"]["test_generation"]["attempts"] = [
        {"attempt": i, "accepted": False, "reason": "the test PASSED on the buggy code, so it does not reproduce the bug"}
        for i in (1, 2, 3)]
    c = codes(diagnose(r))
    assert c["test-passes-on-buggy"]["severity"] == "blocking" and c["bug-not-triggered"]["status"] == "hypothesis"
    err = diagnose({"status": "error", "error": "RuntimeError: docker image build failed", "agent": {}})
    assert err["primary"] == "pipeline-error" and err["findings"][0]["category"] == "environment"


def test_successful_runs_have_no_primary_cause():
    r = record([{"attempt": 1, "edits": [{"file": "src/lib/_sockets.py"}], "executed": True, "problem": None,
                 "runs": [{"status": "pass", "outcomes": []}]}], status="agent-completed")
    r["agent"]["repair"].update(accepted=True, changed_files=["src/lib/_sockets.py"])
    r["outcome"]["repair_validated"] = True
    d = diagnose(r)
    assert d["primary"] is None and "repair-outside-context" in codes(d)


# -- corroboration (curator side) ---------------------------------------------------------------------------

def test_hidden_evaluation_confirms_the_test_and_localisation_hypotheses():
    d = diagnose(record(test_problem="teardown error"))
    facts = {f["code"]: f for f in corroborate(d, EVAL_FAILS_ON_FIXED)}
    assert set(facts["test-fails-on-fixed"]["confirms"]) == {"repair-blames-test", "test-exception-only"}
    assert "localisation-model-disagrees" in facts["localisation-missed-fix-file"]["confirms"]
    assert "not shown: ['src/lib/_sockets.py']" in facts["localisation-missed-fix-file"]["evidence"][0]


def test_hidden_evaluation_refutes_a_wrong_test_suspicion():
    d = diagnose(record(test_problem="teardown error"))
    ev = {"hidden_tests_on_buggy": {"oracle_valid": True},
          "agent_test": {"verdict": "detects-bug", "on_buggy": ["fail"], "on_fixed": ["pass"]},
          "upstream_changed_files": ["src/lib/_eventloop.py"]}
    facts = {f["code"]: f for f in corroborate(d, ev)}
    assert set(facts["test-valid"]["refutes"]) == {"repair-blames-test", "test-exception-only"}
    assert "localisation-model-disagrees" in facts["localisation-covered-fix"]["refutes"]
    assert corroborate(d, {"hidden_tests_on_buggy": {"oracle_valid": False}})[0]["code"] == "oracle-invalid"
    assert corroborate(d, None) == []


def test_mutation_score_is_not_reported_when_the_agent_test_fails_on_the_fix():
    s = summarize_evaluation(EVAL_FAILS_ON_FIXED)
    assert s["agent_test_mutation_score"] is None and s["agent_test_mutation"].startswith("n/a")


def test_report_has_a_diagnosis_section():
    r = record()
    r["diagnosis"] = diagnose(r)
    ev = {**EVAL_FAILS_ON_FIXED, "summary": summarize_evaluation(EVAL_FAILS_ON_FIXED),
          "corroboration": corroborate(r["diagnosis"], EVAL_FAILS_ON_FIXED)}
    text = render_report(r, ev)
    assert "## Diagnosis (agent side, deterministic)" in text and "`repair-no-edits`" in text
    assert "Corroboration by the hidden evaluation" in text and "confirms" in text
    assert render_diagnosis(None, None) == []


# -- lessons ------------------------------------------------------------------------------------------------

def write_run(ws, run_id, rec, ev=None, split="development"):
    d = ws / "projects" / "p" / "shadow" / "experiments" / run_id
    write_json(d / "run.json", {**rec, "run_id": run_id, "task": {"id": "t", "split": split}})
    if ev is not None:
        write_json(d / "evaluation.json", ev)
    return d


def test_lessons_from_an_unsuccessful_run_are_graded_by_evidence():
    by = {l["code"]: l for l in candidate_lessons(record(test_problem="teardown error"), EVAL_FAILS_ON_FIXED)}
    assert by["test-fails-on-fixed"]["confidence"] == "confirmed" and by["test-fails-on-fixed"]["source"] == "evaluation"
    assert by["test-exception-only"]["confidence"] == "confirmed"            # hypothesis, confirmed by evaluation
    assert by["repair-blames-test"]["confidence"] == "confirmed"
    assert any("(model claim)" in e for e in by["repair-blames-test"]["evidence"])
    assert by["localisation-model-disagrees"]["confidence"] == "confirmed"
    assert by["repair-no-edits"]["confidence"] == "observed"
    assert by["repair-no-edits"]["skill"] == "interruption-safety-repair-patterns"
    # routed to the skill that was used for the stage
    assert by["test-exception-only"]["skill"] == "invariant-test-generation"
    # mutants "killed" by a test that fails on the fix are no evidence
    assert not any(c.startswith("mutant-survived") for c in by)
    # without an evaluation the same findings stay hypotheses
    plain = {l["code"]: l for l in candidate_lessons(record(test_problem="teardown error"), {})}
    assert plain["test-exception-only"]["confidence"] == "hypothesis" and "test-fails-on-fixed" not in plain


def test_refuted_hypotheses_are_recorded_but_not_open(isolated_layout):
    ev = {"hidden_tests_on_buggy": {"oracle_valid": True}, "agent_test": {"verdict": "detects-bug"},
          "upstream_changed_files": ["src/lib/_eventloop.py"]}
    write_run(isolated_layout / "workspace", "r-ref", record(test_problem="teardown error"), ev)
    lessons = {load_lesson(p.stem)[0]["code"]: load_lesson(p.stem)[0] for p in extract_lessons("r-ref")}
    assert lessons["repair-blames-test"]["confidence"] == "refuted" and lessons["repair-blames-test"]["status"] == "refuted"
    with pytest.raises(ValueError, match="not open"):
        propose([lessons["repair-blames-test"]["id"]], body="x")


def test_hypotheses_need_an_explicit_decision_and_recurrence_is_counted(isolated_layout, monkeypatch):
    shutil.copytree(ROOT / "skills", isolated_layout / "skills")
    monkeypatch.setenv("ASR_SKILLS_DIR", str(isolated_layout / "skills"))
    ws = isolated_layout / "workspace"
    write_run(ws, "r-a", record())
    first = extract_lessons("r-a")
    assert extract_lessons("r-a") and len(list(first[0].parent.glob("r-a-*.md"))) == len(first)   # idempotent
    write_run(ws, "r-b", record())
    metas = {load_lesson(p.stem)[0]["code"]: load_lesson(p.stem)[0] for p in extract_lessons("r-b")}
    hyp = metas["test-exception-only"]
    assert hyp["confidence"] == "hypothesis" and hyp["recurrence"] == 2 and hyp["seen_in"]
    with pytest.raises(ValueError, match="unconfirmed hypotheses"):
        propose([hyp["id"]], body="x")
    d = propose([hyp["id"]], body="new body\n", summary="check failure origin", allow_hypotheses=True)
    assert (d / "diff.patch").exists()
    summary = {(g["skill"], g["code"]): g for g in lesson_summary()}
    g = summary[("interruption-safety-repair-patterns", "repair-no-edits")]
    assert g["runs"] == ["r-a", "r-b"] and g["confidence"] == {"observed": 2}


def test_a_surviving_upstream_mutant_is_confirmed_only_if_the_reference_tests_kill_it():
    """A mutant the reference tests miss as well may be out of the bug's scope: hypothesis, not a fact."""
    def mutant(i, op):
        return {"id": i, "status": "survived", "operator": op, "function": "connect", "description": ""}
    ev = {"hidden_tests_on_buggy": {"oracle_valid": True}, "agent_test": {"verdict": "detects-bug"},
          "upstream_mutation": {
              "agent_test": {"results": [mutant("U1", "remove-shield"), mutant("U2", "delete-finally-body")]},
              "hidden_tests": {"results": [{"id": "U1", "status": "killed"}, {"id": "U2", "status": "survived"}]}}}
    by = {l["code"]: l for l in candidate_lessons(record(), ev)}
    assert by["mutant-survived:remove-shield"]["confidence"] == "confirmed"
    weak = by["mutant-survived:delete-finally-body"]
    assert weak["confidence"] == "hypothesis" and "reference tests miss it too" in weak["title"]
    assert "outside the reported bug" in weak["generalisation"]
