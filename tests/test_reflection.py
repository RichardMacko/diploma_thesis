"""Reflection after a run: a model writes lessons from the run's numbered facts; the framework grades them."""
from __future__ import annotations

import json

import pytest

from asr.config import RunConfig
from asr.llm.scripted import ScriptedProvider
from asr.pipeline import run_experiment
from asr.skills.reflection import reflect, reflect_run, render_facts, run_facts, validate
from asr.skills.review import pending
from asr.util import read_json
from test_diagnosis import EVAL_FAILS_ON_FIXED, record
from test_experience import store, with_bug
from test_pipeline_e2e import fenced, script, setup_toy

DETECTS = {"agent_test": {"verdict": "detects-bug"},
           "summary": {"agent_test_verdict": "detects-bug", "hidden_tests_pass_on_agent_repair": True,
                       "oracle_valid": True},
           "fix_reference": "diff --git a/src/lib/_pool.py SECRET_REFERENCE_DIFF",
           "upstream_mutation": {"agent_test": {"results": [
               {"id": "U1", "operator": "remove-shield", "function": "Pool.release", "status": "killed",
                "description": "CancelScope(shield=True) -> shield=False"}]},
               "hidden_tests": {"results": [{"id": "U1", "status": "killed"}]}}}


def lesson(**kw):
    base = {"title": "Cancel last inside the block", "kind": "avoid", "stage": "test-generation",
            "skill": "invariant-test-generation", "lesson": "Do not await after cancelling.",
            "applies_when": "cancellation during cleanup", "evidence": ["F1"], "established": True}
    return {**base, **kw}


def reply(*lessons, why=""):
    return fenced("json", json.dumps({"lessons": list(lessons), "nothing_to_learn_because": why}))


# -- facts and grading ----------------------------------------------------------------------------------------

def test_facts_cover_the_run_and_never_the_reference_fix():
    run = with_bug(record(test_problem="teardown"), "task-a")
    facts = run_facts(run, DETECTS, {"v0": "async def test_x(): ..."})
    text = render_facts(facts)
    assert [f["id"] for f in facts] == [f"F{i}" for i in range(1, len(facts) + 1)]
    assert "Repair attempt 1" in text and "teardown" in text and "async def test_x" in text
    assert "Hidden evaluation" in text and "U1 remove-shield: agent test killed, reference tests killed" in text
    ev_facts = [f for f in facts if f["source"] == "evaluation"]
    assert ev_facts and all(f["stage"] == "review" for f in ev_facts)
    # the reference fix (diff, mutant descriptions, its function names) never reaches the model
    assert "SECRET_REFERENCE_DIFF" not in text and "shield=True" not in text and "Pool.release" not in text


def test_the_framework_not_the_model_sets_the_confidence():
    facts = [{"id": "F1", "stage": "repair", "source": "run", "text": "a"},
             {"id": "F2", "stage": "review", "source": "evaluation", "text": "b"}]
    got = validate({"lessons": [
        lesson(),                                                    # cited, shown -> observed
        lesson(title="interpretation", established=False),          # the model's reading -> hypothesis
        lesson(title="invented", evidence=["F9"]),                   # no existing fact -> hypothesis
        lesson(title="works", kind="try-first", evidence=["F2"]),    # recommends; evaluation decides
    ]}, facts, {"summary": {"agent_test_verdict": "fails-on-fixed"}})
    by = {l["title"]: l for l in got}
    assert by["Cancel last inside the block"]["confidence"] == "observed"
    assert by["interpretation"]["confidence"] == "hypothesis"
    assert by["invented"]["confidence"] == "hypothesis" and by["invented"]["unknown_evidence"] == ["F9"]
    assert by["works"]["confidence"] == "hypothesis" and "did not confirm" in by["works"]["graded"]
    assert by["works"]["uses_evaluation"] is True
    assert all(l["confidence"] != "confirmed" for l in got)
    odd = validate({"lessons": [{"title": "empty"}, lesson(kind="confirmed!", stage="?")]}, facts)
    assert len(odd) == 1 and odd[0]["kind"] == "check" and odd[0]["stage"] == "test-generation"   # sanitised
    ok = validate({"lessons": [lesson(kind="try-first", evidence=["F2"])]}, facts, DETECTS)
    assert ok[0]["confidence"] == "observed"


def test_a_reply_without_json_is_an_error_not_an_empty_reflection():
    with pytest.raises(ValueError):
        reflect(record(), None, lambda s, p, purpose: "I think the run went fine.")


# -- in the pipeline and in review ----------------------------------------------------------------------------

def test_a_run_ends_with_a_reflection_whose_lessons_wait_for_review(isolated_layout):
    setup_toy(isolated_layout)
    s = script()
    s["reflection"] = [reply(lesson(evidence=["F1", "F2"]),
                             lesson(title="Pipeline loses the stderr", kind="framework", stage="review"))]
    provider = ScriptedProvider(s)
    cfg = RunConfig(provider="scripted", stability_reruns=1, evaluate=False, disabled_stages=["improve"])
    out = run_experiment("toy-pool", cfg, run_id="refl-1", echo=None, provider=provider)
    run = read_json(out / "run.json")
    assert run["status"] == "agent-completed"
    prompt = dict(provider.requests)["reflection"]
    assert "[F1]" in prompt and "Bug report" in prompt
    assert provider.requests[-1][0] == "reflection"                      # after everything the agent did
    refl = run["reflection"]
    assert [l["confidence"] for l in refl["lessons"]] == ["observed", "observed"]
    assert "fact_list" not in refl and (out / "reflection.json").exists()
    assert read_json(out / "reflection.json")["fact_list"][0]["id"] == "F1"
    assert any(c["purpose"] == "reflection" for c in run["llm"]["calls_detail"])
    cands = [c for c in pending() if c["code"].startswith("reflection:")]
    assert [c["title"] for c in cands] == ["Cancel last inside the block"]     # framework notes are not offered
    assert cands[0]["kind_label"] == "model reflection (avoid)" and "Written by a model" in cands[0]["hint"]
    assert any(e.startswith("[F1]") for e in cands[0]["evidence"][0]["lines"])
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "## Reflection" in report and "note for the framework developer" in report


def test_a_failed_reflection_does_not_break_the_run(isolated_layout):
    setup_toy(isolated_layout)
    cfg = RunConfig(provider="scripted", stability_reruns=1, evaluate=False, disabled_stages=["improve"])
    out = run_experiment("toy-pool", cfg, run_id="refl-2", echo=None, provider=ScriptedProvider(script()))
    run = read_json(out / "run.json")
    assert run["status"] == "agent-completed" and "error" in run["reflection"]
    out = run_experiment("toy-pool", RunConfig(provider="scripted", stability_reruns=1, evaluate=False,
                                               disabled_stages=["improve"], reflect=False),
                         run_id="refl-3", echo=None, provider=ScriptedProvider(script()))
    assert "reflection" not in read_json(out / "run.json")


def test_reflecting_on_an_earlier_run(isolated_layout):
    ws = isolated_layout / "workspace"
    d = store(ws, "r-old", with_bug(record(), "task-a"), EVAL_FAILS_ON_FIXED)
    store(ws, "r-held", with_bug(record(), "task-h"), EVAL_FAILS_ON_FIXED, split="heldout")
    provider = ScriptedProvider({"reflection": [reply(lesson(kind="check", stage="repair", evidence=["F3"]))]})
    r = reflect_run("r-old", provider=provider)
    assert r["lessons"][0]["confidence"] == "observed" and r["learning"]["recorded"] is True
    assert (d / "reflection-llm").is_dir() and (d / "reflection.json").exists()
    assert not (d / "llm").exists()                                         # the run's own transcript untouched
    assert read_json(d / "run.json")["reflection"]["when"] == "after the run (asr reflect)"
    assert any(c["code"].startswith("reflection:repair:") for c in pending())
    with pytest.raises(FileExistsError):
        reflect_run("r-old", provider=provider)
    with pytest.raises(PermissionError):
        reflect_run("r-held", provider=provider)                            # held-out: never learned from
