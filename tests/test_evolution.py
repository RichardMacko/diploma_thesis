"""Level C: lessons -> proposal -> apply (version bump, history snapshot, CHANGELOG links)."""
import shutil
from pathlib import Path

import pytest

from asr.skills import SkillRegistry
from asr.skills.evolution import apply_proposal, bump, extract_lessons, propose
from asr.util import write_json

ROOT = Path(__file__).resolve().parents[1]


def fake_run(ws, run_id, split="development"):
    d = ws / "projects" / "p" / "shadow" / "experiments" / run_id
    write_json(d / "run.json", {
        "run_id": run_id, "task": {"id": "t", "split": split},
        "skills": [{"name": "invariant-test-generation", "version": "1.0.0"},
                   {"name": "interruption-safety-repair-patterns", "version": "1.0.0"}],
        "agent": {"improvement": {"history": [{"event": "rejected", "reasons": ["lost bug detection"]}]}}})
    write_json(d / "evaluation.json", {
        "hidden_tests_on_agent_repair": {"passed": False, "failures": [
            {"nodeid": "tests/t.py::test_x", "kind": "assertion", "message": "Failed: DID NOT RAISE Cancelled"}]},
        "upstream_mutation": {"agent_test": {"results": [{"id": "U1", "status": "survived", "operator": "drop-cancel-checkpoint",
                                                          "function": "C.cleanup", "description": "removed checkpoint"}]},
                              "hidden_tests": {"results": [{"id": "U1", "status": "killed"}]}}})
    return d


def test_bump():
    assert bump("1.0.0") == "1.1.0" and bump("1.2.3", "patch") == "1.2.4" and bump("1.2.3", "major") == "2.0.0"


def test_lessons_proposal_apply(isolated_layout, monkeypatch):
    shutil.copytree(ROOT / "skills", isolated_layout / "skills")
    monkeypatch.setenv("ASR_SKILLS_DIR", str(isolated_layout / "skills"))
    fake_run(isolated_layout / "workspace", "r1")
    lessons = extract_lessons("r1")
    kinds = {p.read_text().split("skill: ")[1].split("\n")[0] for p in lessons}
    assert kinds == {"interruption-safety-repair-patterns", "invariant-test-generation", "test-evaluation-mutation"}
    lesson = next(p.stem for p in lessons if "invariant-test-generation" in p.read_text())
    reg = SkillRegistry()
    body = reg.skills["invariant-test-generation"].body + "\n8. Always assert that cancellation reaches the caller.\n"
    d = propose([lesson], body=body, summary="Require a propagation assertion")
    assert "+8. Always assert" in (d / "diff.patch").read_text()
    with pytest.raises(ValueError, match="assess it"):
        apply_proposal(d.name)              # P3: never applied without an assessment or a written reason
    assert apply_proposal(d.name, unevaluated_reason="unit test of the mechanics") == "1.1.0"
    sk = isolated_layout / "skills" / "invariant-test-generation"
    assert (sk / "history" / "1.0.0" / "SKILL.md").exists() and (sk / "history" / "1.0.0" / "invariants.toml").exists()
    cl = (sk / "CHANGELOG.md").read_text()
    assert "## 1.1.0" in cl and lesson in cl and "r1" in cl and "WITHOUT assessment" in cl
    assert SkillRegistry(overrides={"invariant-test-generation": "1.0.0"}).skills["invariant-test-generation"].version == "1.0.0"
    with pytest.raises(ValueError):
        apply_proposal(d.name)  # already applied


def test_heldout_runs_do_not_feed_skill_evolution(isolated_layout):
    fake_run(isolated_layout / "workspace", "r2", split="heldout")
    with pytest.raises(PermissionError):
        extract_lessons("r2")
