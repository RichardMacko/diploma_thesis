"""P3: a proposed skill version is assessed against the current one before a human decides.

Development tasks decide; held-out tasks only confirm afterwards. Both arms run under identical
conditions; the verdict uses validity, reproduction, repair correctness, mutation, regressions,
time and cost; only an accepted proposal (or an explicit, recorded exception) is applied."""
import shutil
from pathlib import Path

import pytest

from asr.config import RunConfig
from asr.llm.scripted import ScriptedProvider
from asr.skills import SkillRegistry
from asr.skills.assessment import (DEFAULT_CRITERIA, decide, execute_assessment, plan_assessment, run_metrics,
                                   summarize_assessment, verdict)
from asr.skills.evolution import apply_proposal, load_proposal_meta, propose
from asr.util import read_json, write_json
from test_pipeline_e2e import WEAK_TEST, fenced, script, setup_toy

ROOT = Path(__file__).resolve().parents[1]
SKILL = "invariant-test-generation"


def agg(**kw):
    base = {"runs": 4, "errors": 0, "reproduced": 1.0, "test_valid": 0.5, "test_invalid": 0.5, "repair_validated": 0.5,
            "repair_correct": 0.5, "regression_clean": 1.0, "mutation_score": 0.6, "seconds": 100.0, "cost_usd": 0.4,
            "llm_calls": 8}
    return {**base, **kw}


def test_run_metrics_cover_more_than_repair_success():
    run = {"status": "agent-completed", "seconds": 120, "llm": {"cost_usd": 0.3, "calls": 7},
           "outcome": {"test_reproduces_bug": True, "repair_validated": True, "regression_status": "clean"},
           "diagnosis": {"primary": None}}
    ev = {"hidden_tests_on_buggy": {"oracle_valid": True},
          "summary": {"agent_test_verdict": "detects-bug", "hidden_tests_pass_on_agent_repair": True,
                      "agent_test_mutation_score": 0.8}}
    m = run_metrics(run, ev)
    assert (m["reproduced"], m["test_valid"], m["test_invalid"], m["repair_correct"], m["regression_clean"]) == \
        (True, True, False, True, True)
    assert m["mutation_score"] == 0.8 and m["cost_usd"] == 0.3 and m["seconds"] == 120
    # an invalid oracle cannot judge validity or correctness
    bad = run_metrics(run, {**ev, "hidden_tests_on_buggy": {"oracle_valid": False}})
    assert bad["test_valid"] is None and bad["repair_correct"] is None and bad["reproduced"] is True


def test_verdict_rules():
    c = DEFAULT_CRITERIA
    task = {"t": {"baseline": agg(), "candidate": agg()}}
    assert verdict(agg(), agg(), task, c)[0] == "no-improvement"
    better = agg(test_valid=0.75, test_invalid=0.25)
    v, reg, imp = verdict(agg(), better, {"t": {"baseline": agg(), "candidate": better}}, c)
    assert v == "improved" and any(i.startswith("test_valid") for i in imp)
    # an improvement elsewhere does not excuse a regression
    mixed = agg(test_valid=0.75, repair_correct=0.25)
    assert verdict(agg(), mixed, {"t": {"baseline": agg(), "candidate": mixed}}, c)[0] == "regression"
    # one task collapsing is a regression even if the overall mean holds
    per_task = {"a": {"baseline": agg(test_valid=1.0), "candidate": agg(test_valid=0.0)},
                "b": {"baseline": agg(test_valid=0.0), "candidate": agg(test_valid=1.0)}}
    v, reg, _ = verdict(agg(), agg(), per_task, c)
    assert v == "regression" and any(r.startswith("a: test_valid") for r in reg)
    # cost and time count
    v, reg, _ = verdict(agg(), agg(test_valid=0.75, cost_usd=0.9), task, c)
    assert v == "regression" and any(r.startswith("cost_usd") for r in reg)


@pytest.fixture
def toy_with_proposal(isolated_layout, monkeypatch):
    shutil.copytree(ROOT / "skills", isolated_layout / "skills")
    monkeypatch.setenv("ASR_SKILLS_DIR", str(isolated_layout / "skills"))
    setup_toy(isolated_layout)
    body = SkillRegistry().skills[SKILL].body + "\n8. Name the invariant in every assertion message.\n"
    # a proposal needs lessons; write one by hand (the mechanics, not the evidence, are under test)
    les = isolated_layout / "knowledge" / "lessons"
    les.mkdir(parents=True, exist_ok=True)
    (les / "r0-L1.md").write_text(f"---\nid: r0-L1\nrun: r0\ntask: other\nskill: {SKILL}\nkind: failure\n"
                                  "confidence: confirmed\nstatus: open\n---\n# x\n", encoding="utf-8")
    d = propose(["r0-L1"], body=body, summary="name invariants")
    return isolated_layout, d.name


def test_plan_keeps_heldout_tasks_out_of_decisions(toy_with_proposal, isolated_layout):
    _, pid = toy_with_proposal
    t = isolated_layout / "tasks" / "toy-pool" / "task.toml"
    with pytest.raises(ValueError, match="held-out confirmation only after a decision"):
        plan_assessment(pid, purpose="heldout-confirmation")
    text = t.read_text()
    t.write_text(text.replace('id = "toy-pool"\n', 'id = "toy-pool"\nsplit = "heldout"\n'))
    with pytest.raises(ValueError, match="'heldout' split"):
        plan_assessment(pid, tasks=["toy-pool"])
    with pytest.raises(ValueError, match="no ready development task"):
        plan_assessment(pid)


def test_plan_is_paired_interleaved_and_pins_both_versions(toy_with_proposal):
    _, pid = toy_with_proposal
    plan = read_json(plan_assessment(pid, tasks=["toy-pool"], repeats=2, config={"provider": "scripted"}) / "plan.json")
    arms = [e["arm"] for e in plan["schedule"]]
    assert arms == ["baseline", "candidate", "candidate", "baseline"]          # A/B order alternates
    assert plan["arms"] == {"baseline": {SKILL: "1.0.0"}, "candidate": {SKILL: f"proposal:{pid}"}}
    assert plan["config"]["experience"] == "off" and plan["config"]["evaluate"] is True
    assert plan["split"] == "development" and plan["purpose"] == "decision"
    reg = SkillRegistry(overrides={SKILL: f"proposal:{pid}"})
    assert reg.skills[SKILL].version == "1.1.0" and "Name the invariant" in reg.skills[SKILL].body


def test_plan_pins_the_current_experience_version(toy_with_proposal):
    """A review during a long assessment must not change one arm's input: 'latest' becomes a fixed version."""
    from asr.agent.experience import experience_file, experience_id
    _, pid = toy_with_proposal
    text = "# Experience\n\n## E1: hint\n\nAssert the invariant.\n\n- stage: test-generation\n"
    experience_file().write_text(text, encoding="utf-8")
    plan = read_json(plan_assessment(pid, tasks=["toy-pool"], config={"provider": "scripted",
                                                                       "experience": "latest"}) / "plan.json")
    assert plan["config"]["experience"] == experience_id(text)


def test_end_to_end_assessment_decision_and_apply(toy_with_proposal, isolated_layout):
    _, pid = toy_with_proposal
    s = script()
    s["test-generation"] = [fenced("python", WEAK_TEST)]
    cfg = {"provider": "scripted", "stability_reruns": 1, "max_improvement_iterations": 1,
           "disabled_stages": ["improve"]}
    aid = plan_assessment(pid, tasks=["toy-pool"], repeats=2, config=cfg).name
    done = execute_assessment(aid, provider_factory=lambda: ScriptedProvider(s), echo=None)
    assert len(done) == 4
    summary = summarize_assessment(aid)
    assert summary["condition_problems"] == [] and summary["missing_runs"] == []
    assert summary["baseline"]["runs"] == summary["candidate"]["runs"] == 2
    assert summary["baseline"]["test_valid"] == 1.0 and summary["candidate"]["repair_correct"] == 1.0
    # identical scripted behaviour -> no improvement shown
    assert summary["verdict"] == "no-improvement"
    assert load_proposal_meta(pid)["status"] == "assessed"
    run = read_json(next((isolated_layout / "workspace").glob(f"projects/*/shadow/experiments/{aid}-toy-pool-candidate-r1"))
                    / "run.json")
    assert {s["name"]: s["version"] for s in run["skills"]}[SKILL] == "1.1.0"
    assert run["config"]["assessment"] == aid and run["config"]["arm"] == "candidate"
    # the human gate
    with pytest.raises(ValueError, match="needs an 'improved' verdict"):
        decide(pid, "accept", "looks good")
    with pytest.raises(ValueError, match="assess it"):
        apply_proposal(pid)
    r = decide(pid, "accept", "clearer guidance; no measurable effect on the toy task", override=True)
    assert r["override"] and r["verdict"] == "no-improvement"
    assert apply_proposal(pid) == "1.1.0"
    cl = (isolated_layout / "skills" / SKILL / "CHANGELOG.md").read_text()
    assert aid in cl and "accepted with override" in cl


def test_rejected_proposals_are_never_applied(toy_with_proposal):
    _, pid = toy_with_proposal
    decide(pid, "reject", "no improvement")
    with pytest.raises(ValueError, match="rejected"):
        apply_proposal(pid, unevaluated_reason="try anyway")
    with pytest.raises(ValueError, match="already rejected"):
        decide(pid, "accept", "changed my mind", override=True)


def test_condition_differences_invalidate_the_verdict(toy_with_proposal, isolated_layout):
    _, pid = toy_with_proposal
    s = script()
    s["test-generation"] = [fenced("python", WEAK_TEST)]
    cfg = {"provider": "scripted", "stability_reruns": 1, "disabled_stages": ["improve"]}
    aid = plan_assessment(pid, tasks=["toy-pool"], repeats=1, config=cfg).name
    execute_assessment(aid, provider_factory=lambda: ScriptedProvider(s), echo=None)
    # tamper: pretend the baseline ran with another model
    p = next((isolated_layout / "workspace").glob(f"projects/*/shadow/experiments/{aid}-toy-pool-baseline-r1")) / "run.json"
    run = read_json(p)
    run["config"]["model"] = "other-model"
    write_json(p, run)
    summary = summarize_assessment(aid)
    assert summary["verdict"] == "invalid-conditions" and any("model" in c for c in summary["condition_problems"])
