import shutil
import textwrap
from pathlib import Path

from asr.skills import SkillRegistry
from asr.skills.frontmatter import split_frontmatter

ROOT = Path(__file__).resolve().parents[1]


def test_frontmatter_subset():
    meta, body = split_frontmatter(textwrap.dedent("""\
        ---
        name: x
        version: 1.2.0
        stages: [analysis, repair]
        applies_when:
          frameworks: [anyio, trio]
          keywords:
            - cancel
        ---
        Body
        """))
    assert meta["version"] == "1.2.0" and meta["stages"] == ["analysis", "repair"]
    assert meta["applies_when"] == {"frameworks": ["anyio", "trio"], "keywords": ["cancel"]}
    assert body.strip() == "Body"


def test_repository_skills_load_and_are_versioned():
    reg = SkillRegistry(ROOT / "skills")
    assert len(reg.skills) == 8
    for s in reg.skills.values():
        assert s.version.count(".") == 2 and s.stages and s.description
        assert (s.path / "CHANGELOG.md").read_text().find(s.version) > 0


def test_selection_by_stage_and_framework():
    reg = SkillRegistry(ROOT / "skills")
    sel = reg.select("analysis", {"frameworks": {"anyio"}, "keywords": {"cancel"}, "resources": {"directory"}})
    names = [s.name for s in sel.skills]
    assert names[0] == "interruption-safety-analysis" and "async-resource-lifecycle-analysis" in names
    none = reg.select("analysis", {"frameworks": {"twisted"}})
    assert not none.skills and none.rejected


def test_ablation_and_version_pin(tmp_path):
    shutil.copytree(ROOT / "skills", tmp_path / "skills")
    d = tmp_path / "skills" / "invariant-test-generation"
    (d / "history" / "0.9.0").mkdir(parents=True)
    (d / "history" / "0.9.0" / "SKILL.md").write_text((d / "SKILL.md").read_text().replace("version: 1.0.0", "version: 0.9.0"))
    reg = SkillRegistry(tmp_path / "skills", overrides={"invariant-test-generation": "0.9.0"},
                        disabled=["regression-validation-review"])
    assert reg.skills["invariant-test-generation"].version == "0.9.0"
    assert "regression-validation-review" not in reg.versions()
