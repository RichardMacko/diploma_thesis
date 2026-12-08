"""The learning cycle between runs: records -> human review -> experience -> guidance in later runs.

* after a run its lessons are recorded automatically; nothing enters the experience without a decision;
* ``asr review`` groups the same finding from several runs and says whether it is new, already known,
  or contradicts the experience;
* the experience is one human-readable file the agent reads; a run keeps a copy of what it read;
* lessons are graded (confirmed / observed / hypothesis); hypotheses are presented as checks;
* a run never receives experience derived from its own task; the strategy prior is bounded."""
import json

import pytest

from asr.agent.experience import (MAX_PRIOR, Experience, experience_dir, experience_file, experience_id,
                                  parse_experience, resolve_snapshot)
from asr.agent.strategy import shortlist_of
from asr.config import RunConfig
from asr.llm.scripted import ScriptedProvider
from asr.pipeline import run_experiment
from asr.skills.experience import skill_feedback_of, strategy_outcome
from asr.skills.review import decide, learn_from_run, pending, skill_candidates
from asr.util import read_json, write_json
from test_diagnosis import EVAL_FAILS_ON_FIXED, record, write_run
from test_pipeline_e2e import WEAK_TEST, fenced, script, setup_toy

DETECTS = {"hidden_tests_on_buggy": {"oracle_valid": True}, "agent_test": {"verdict": "detects-bug"},
           "summary": {"hidden_tests_pass_on_agent_repair": True}}


def with_bug(rec, task, strategy="cancel-at-await-point", framework="anyio", rationale="", timing="after-acquire"):
    rec = json.loads(json.dumps(rec))
    an = rec["agent"]["analysis"]
    an["static"]["features"] = {"frameworks": [framework], "resources": ["socket"]}
    an["model"].update(trigger="cancellation", timing=timing)
    rec["agent"]["strategy"] = {"choice": {"strategy": strategy, "rationale": rationale}}
    rec["task"] = {"id": task, "split": "development"}
    return rec


def store(ws, run_id, rec, ev=None, split="development", **extra):
    d = write_run(ws, run_id, rec, ev, split=split)
    data = read_json(d / "run.json")
    data["task"] = {**rec["task"], "split": split}
    data.update(extra)
    write_json(d / "run.json", data)
    return d


def by_code(cands):
    return {c["code"]: c for c in cands}


# -- review: records -> decision -> experience ------------------------------------------------------------------

def test_review_groups_findings_and_only_approved_ones_enter_the_experience(isolated_layout):
    ws = isolated_layout / "workspace"
    store(ws, "r-dev", with_bug(record(test_problem="teardown"), "task-a"), EVAL_FAILS_ON_FIXED)
    store(ws, "r-dev2", with_bug(record(), "task-b"))
    store(ws, "r-held", with_bug(record(), "task-h"), EVAL_FAILS_ON_FIXED, split="heldout")
    store(ws, "r-replay", with_bug(record(), "task-a"), config={"replay_from": "r-dev"})
    cands = pending()
    c = by_code(cands)["test-exception-only"]
    assert [r for r, _ in c["runs"]] == ["r-dev", "r-dev2"]                    # one finding, two runs
    assert c["status"] == "new" and c["confidence"] == "confirmed"              # best evidence of the group
    every_run = {r for x in cands for r, _ in x["runs"]}
    assert "r-held" not in every_run and "r-replay" not in every_run            # never learned from
    assert not experience_file().exists() and resolve_snapshot("latest") is None   # nothing without a decision
    r = decide(c["id"], "add")
    text = experience_file().read_text(encoding="utf-8")
    entry = parse_experience(text)[0]
    assert r["entry"] == entry["id"] == "E1" and entry["runs"] == ["r-dev", "r-dev2"]
    assert entry["stages"] == ["test-generation"] and entry["confidence"] == "confirmed"
    # agent-safe: the evidence (failure output, reference-fix files) stays in the records
    assert "ClosedResourceError" not in text and "src/lib/_sockets.py" not in text
    assert resolve_snapshot("latest")["id"] == experience_id(text)
    assert c["id"] not in {x["id"] for x in pending()}
    other = by_code(pending())["repair-no-edits"]
    decide(other["id"], "reject", note="fixed in the framework")
    assert "repair-no-edits" not in by_code(pending())


def test_a_known_finding_adds_evidence_and_a_rejected_one_returns_only_with_new_runs(isolated_layout):
    ws = isolated_layout / "workspace"
    store(ws, "r1", with_bug(record(), "task-a"))
    decide(by_code(pending())["test-exception-only"]["id"], "add", text="My own general wording.")
    decide(by_code(pending())["repair-no-edits"]["id"], "reject")
    store(ws, "r2", with_bug(record(), "task-b"))
    cands = by_code(pending())
    known = cands["test-exception-only"]
    assert known["status"] == "known" and known["pending_runs"] == ["r2"] and "E1" in known["relation"]
    assert known["text"] == "My own general wording."                       # the approved wording is kept
    assert cands["repair-no-edits"]["pending_runs"] == ["r2"]               # back, because a new run shows it
    r = decide(known["id"], "add")
    assert r["merged"] and r["entry"] == "E1"
    (entry,) = [e for e in parse_experience(experience_file().read_text(encoding="utf-8")) if e["id"] == "E1"]
    assert entry["runs"] == ["r1", "r2"] and entry["text"] == "My own general wording."


def test_strategy_results_are_grouped_by_kind_of_bug_and_contradictions_are_flagged(isolated_layout):
    ws = isolated_layout / "workspace"
    store(ws, "s1", with_bug(record(status="agent-completed"), "task-a", "pre-cancelled-scope"), DETECTS)
    store(ws, "s2", with_bug(record(status="agent-completed"), "task-b", "pre-cancelled-scope"), DETECTS)
    store(ws, "s3", with_bug(record(status="agent-completed"), "task-c", "pre-cancelled-scope", timing="before"),
          DETECTS)
    cands = [c for c in pending() if c["kind"] == "strategy"]
    assert sorted(len(c["runs"]) for c in cands) == [1, 2]                  # same bug kind grouped, other timing apart
    two = next(c for c in cands if len(c["runs"]) == 2)
    decide(two["id"], "add")
    store(ws, "s4", with_bug(record(status="agent-completed"), "task-d", "pre-cancelled-scope"), EVAL_FAILS_ON_FIXED)
    bad = next(c for c in pending() if c["kind"] == "strategy" and c["result"] == "invalid-test")
    assert bad["status"] == "contradicts" and "E1" in bad["relation"]
    exp = Experience(resolve_snapshot("latest"), "task-z")
    prior = exp.strategy_prior(["pre-cancelled-scope"], {"frameworks": {"anyio"}}, {"trigger": "cancellation"})
    assert prior["pre-cancelled-scope"]["adjustment"] > 0                   # approved results feed the prior


def test_the_agent_correcting_a_skill_becomes_a_reviewable_lesson(isolated_layout):
    ws = isolated_layout / "workspace"
    said = ("Cancel the scope as the last statement of the block. The template also needs one change: omit the "
            "inner pytest.raises, which would catch the cancellation first.")
    store(ws, "f1", with_bug(record(status="agent-completed"), "task-a", "pre-cancelled-scope", rationale=said), DETECTS)
    rec = with_bug(record(status="agent-completed"), "task-b", "pre-cancelled-scope")
    rec["agent"]["strategy"]["choice"]["skill_feedback"] = [
        {"skill": "deterministic-interruption-injection", "part": "pre-cancelled-scope template",
         "problem": "cancels before the operation", "change": "cancel after the work whose effect must survive"}]
    store(ws, "f2", rec, EVAL_FAILS_ON_FIXED)
    assert skill_feedback_of(read_json(ws / "projects/p/shadow/experiments/f1/run.json"))[0]["origin"] == "rationale"
    c = by_code(pending())["skill-feedback:template:pre-cancelled-scope"]
    assert [r for r, _ in c["runs"]] == ["f1", "f2"] and c["kind_label"] == "skill correction"
    assert c["skill"] == "deterministic-interruption-injection" and c["hint"]
    assert c["stages"] == ["strategy", "test-generation"]
    ev = {e["run"]: e for e in c["evidence"]}
    assert ev["f1"]["confidence"] == "observed"        # what the agent built that way held up in the hidden evaluation
    assert ev["f2"]["confidence"] == "hypothesis"      # its test failed on the fix: the claim is not supported
    decide(c["id"], "add", text="For a bug during cleanup, cancel after the work whose effect must survive.")
    sc = skill_candidates()
    assert sc and sc[0]["skill"] == "deterministic-interruption-injection" and sc[0]["runs"] == 2
    assert sc[0]["command"].startswith("asr skills propose --lesson ")


def test_learning_after_a_run_skips_replays_and_heldout(isolated_layout):
    assert learn_from_run({"run_id": "x", "status": "agent-completed", "task": {"split": "heldout"}})["recorded"] is False
    assert "replay" in learn_from_run({"run_id": "x", "status": "agent-completed",
                                       "task": {"split": "development"}}, replay=True)["reason"]


def test_strategy_outcome_categories():
    assert strategy_outcome({}, {"agent_test": {"verdict": "detects-bug"}}) == ("valid-reproduction", "confirmed")
    assert strategy_outcome({}, {"agent_test": {"verdict": "detects-bug"},
                                 "hidden_tests_on_buggy": {"oracle_valid": False}}) is None
    not_triggered = {"agent": {"test_generation": {"attempts": [{"reason": "the test PASSED on the buggy code"}]}}}
    assert strategy_outcome(not_triggered, None) == ("not-triggered", "observed")


# -- the experience file ---------------------------------------------------------------------------------------

HAND_WRITTEN = """# Experience

Notes.

## E1: Keep setup failure-free

Keep setup and teardown free of failure modes.

- kind: lesson
- stage: test-generation
- skill: invariant-test-generation
- confidence: confirmed
- frameworks: anyio
- trigger: cancellation
- seen in: r1 (other), r2 (other2)

## E2: Only from the toy task

Own task only.

- stage: repair
- confidence: confirmed
- seen in: r5 (toy-pool)

## E3: `cancel-at-await-point` invalid

- kind: strategy
- strategy: cancel-at-await-point
- result: invalid-test
- confidence: confirmed
- frameworks: anyio
- trigger: cancellation
- seen in: bad1 (other)
"""


def test_the_experience_file_is_readable_and_versions_are_pinned(isolated_layout):
    experience_file().write_text(HAND_WRITTEN, encoding="utf-8")
    snap = resolve_snapshot("latest")
    assert snap["id"] == experience_id(HAND_WRITTEN)
    assert [l["id"] for l in snap["lessons"]] == ["E1", "E2"] and snap["strategies"][0]["run"] == "bad1"
    with pytest.raises(FileNotFoundError):
        resolve_snapshot("X-0000000000")                      # a version exists only once a run/plan froze it
    write_json(experience_dir() / "E-old.json", {"version": 1, "id": "E-old", "lessons": [], "strategies": []})
    assert resolve_snapshot("E-old")["id"] == "E-old"         # runs of the earlier snapshot format still replay


# -- using experience --------------------------------------------------------------------------------------------

SNAP = {"version": 1, "id": "E-test", "created": "now", "lessons": [
    {"id": "invariant-test-generation/test-invalid-failure", "skill": "invariant-test-generation",
     "code": "test-invalid-failure", "stage": "test-generation", "confidence": "confirmed",
     "guidance": "Keep setup and teardown free of failure modes.", "runs": ["r1", "r2"], "tasks": ["other", "other2"],
     "features": {"frameworks": ["asyncio"], "trigger": "cancellation", "timing": "", "resources": []}},
    {"id": "invariant-test-generation/test-exception-only", "skill": "invariant-test-generation",
     "code": "test-exception-only", "stage": "test-generation", "confidence": "hypothesis",
     "guidance": "Prefer pytest.raises plus an explicit invariant assertion.", "runs": ["r3"], "tasks": ["other"],
     "features": {"frameworks": ["asyncio"], "trigger": "cancellation"}},
    {"id": "invariant-test-generation/test-self-error", "skill": "invariant-test-generation",
     "code": "test-self-error", "stage": "test-generation", "confidence": "hypothesis",
     "guidance": "Unrelated hypothesis.", "runs": ["r4"], "tasks": ["other"], "features": {"frameworks": ["trio"]}},
    {"id": "interruption-safety-repair-patterns/repair-no-edits", "skill": "interruption-safety-repair-patterns",
     "code": "repair-no-edits", "stage": "repair", "confidence": "confirmed", "guidance": "Own task only.",
     "runs": ["r5"], "tasks": ["toy-pool"], "features": {}}],
    "strategies": [
        {"run": f"v{i}", "task": "other", "strategy": "pre-cancelled-scope", "result": "valid-reproduction",
         "confidence": "confirmed", "features": {"frameworks": ["asyncio"], "trigger": "cancellation"}} for i in range(5)] + [
        {"run": "bad1", "task": "other", "strategy": "cancel-at-await-point", "result": "invalid-test",
         "confidence": "confirmed", "features": {"frameworks": ["asyncio"], "trigger": "cancellation"}},
        {"run": "own", "task": "toy-pool", "strategy": "cancel-at-await-point", "result": "invalid-test",
         "confidence": "confirmed", "features": {}}]}
FEATURES = {"frameworks": {"asyncio"}, "interruption_types": {"cancellation"}, "resources": set()}


def test_guidance_shows_every_eligible_entry_and_never_the_own_task():
    exp = Experience(SNAP, "toy-pool")
    g = exp.guidance("test-generation", FEATURES, {"trigger": "cancellation"})
    # the framework no longer judges relevance: every entry of the stage is shown, ordered by similarity
    assert [x["code"] for x in g] == ["test-invalid-failure", "test-exception-only", "test-self-error"]
    assert g[0]["relevance"] > g[1]["relevance"] and "same trigger (cancellation)" in g[0]["why"]
    block = exp.prompt_block(g)
    assert "evidence, not rules" in block and "confirmed; seen in 2 run(s)" in block
    assert "Check whether this applies (unconfirmed): Prefer pytest.raises" in block
    assert "Decide yourself which of them fit THIS bug" in block and "experience_used" in block
    assert exp.guidance("repair", FEATURES) == []               # only evidence from this very task
    small = Experience(SNAP, "toy-pool")
    assert len(small.guidance("test-generation", FEATURES, budget=10)) == 1     # budget: the most similar first
    assert len(small.omitted["test-generation"]) == 2


def test_the_model_reports_which_entries_it_used():
    exp = Experience(SNAP, "toy-pool")
    reply = ('```json\n{"experience_used": [{"id": "E1", "how": "asserted the invariant"}, {"id": "E9", "how": "x"}],'
             ' "experience_ignored": [{"id": "E2", "why": "other bug"}]}\n```\n```python\ndef test(): pass\n```')
    use = exp.note_use("test-generation", reply, ["E1", "E2", "E3"])
    assert [u["id"] for u in use["used"]] == ["E1"] and use["ignored"][0]["why"] == "other bug"
    assert use["not_mentioned"] == ["E3"] and use["unknown_ids"] == ["E9"]
    assert exp.note_use("repair", "no report", ["E1"]) is None and exp.model_use["repair"]["reported"] is False
    assert exp.to_dict()["model_use"]["test-generation"]["used"][0]["how"] == "asserted the invariant"


def test_strategy_prior_is_bounded_excludes_the_own_task_and_keeps_alternatives():
    exp = Experience(SNAP, "toy-pool")
    prior = exp.strategy_prior(["pre-cancelled-scope", "cancel-at-await-point", "timeout-expiry"], FEATURES,
                               {"trigger": "cancellation"})
    assert prior["pre-cancelled-scope"]["adjustment"] == MAX_PRIOR          # 5 confirmed successes, capped
    assert prior["cancel-at-await-point"]["adjustment"] < 0 and prior["cancel-at-await-point"]["runs"] == ["bad1"]
    assert "timeout-expiry" not in prior                                     # no experience: unchanged
    cands = [{"name": "cancel-at-await-point", "rule_score": 4, "score": 3.0},
             {"name": "pre-cancelled-scope", "rule_score": 1, "score": 3.0},
             {"name": "timeout-expiry", "rule_score": 1, "score": 1}]
    cands.sort(key=lambda c: -c["score"])
    names = [c["name"] for c in shortlist_of(cands)]
    assert "cancel-at-await-point" in names and len(names) >= 2


def test_a_run_reads_the_experience_records_its_use_and_offers_its_lessons(isolated_layout):
    setup_toy(isolated_layout)
    experience_file().write_text(HAND_WRITTEN.replace("anyio", "asyncio"), encoding="utf-8")
    s = script()
    s["test-generation"] = [fenced("python", WEAK_TEST)]
    provider = ScriptedProvider(s)
    cfg = RunConfig(provider="scripted", stability_reruns=1, evaluate=False, disabled_stages=["improve"])
    out = run_experiment("toy-pool", cfg, run_id="exp-on", echo=None, provider=provider)
    run = read_json(out / "run.json")
    assert run["status"] == "agent-completed", run.get("error") or run.get("stop_reason")
    ex = run["experience"]
    vid = experience_id(HAND_WRITTEN.replace("anyio", "asyncio"))
    assert ex["snapshot"] == vid and ex["mode"] == "latest"
    # the exact experience the run read is kept with the run and as a version for replays/assessments
    assert (out / "experience.md").read_text(encoding="utf-8") == experience_file().read_text(encoding="utf-8")
    assert resolve_snapshot(vid)["id"] == vid
    assert [i["id"] for i in ex["used"]["test-generation"]] == ["E1"]
    assert run["skill_selection"]["test-generation"]["experience"][0]["id"] == "E1"
    prompts = dict((purpose, p) for purpose, p in provider.requests)
    assert f"<experience version=\"{vid}\">" in prompts["test-generation"]
    assert "Own task only" not in json.dumps(provider.requests)            # E2 comes only from this task
    assert "skill_feedback" in prompts["strategy"] and "skill_feedback" in prompts["repair"]
    # after the run its lessons are recorded and offered for review, never added by themselves
    assert run["learning"]["recorded"] is True and run["learning"]["pending"]
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "## Experience used" in report and "## What this run can teach" in report and "asr review" in report
    assert len(parse_experience(experience_file().read_text(encoding="utf-8"))) == 3
    # the same run without experience
    out2 = run_experiment("toy-pool", RunConfig(provider="scripted", stability_reruns=1, evaluate=False,
                                                disabled_stages=["improve"], experience="off"),
                          run_id="exp-off", echo=None, provider=ScriptedProvider(s))
    run2 = read_json(out2 / "run.json")
    assert run2["experience"]["snapshot"] is None and "experience" not in run2["skill_selection"]["test-generation"]
    assert not (out2 / "experience.md").exists()
