"""The agent side must not be able to reach the hidden oracle."""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "asr"
AGENT_SIDE = ["agent", "llm", "mutation", "skills/registry.py", "skills/frontmatter.py", "execution", "workspace",
              "config.py"]


def _files():
    for entry in AGENT_SIDE:
        p = SRC / entry
        yield from (p.rglob("*.py") if p.is_dir() else [p])


def test_agent_side_never_imports_evaluation():
    for f in _files():
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                mods = [node.module or ""]
            for m in mods:
                assert not m.startswith("asr.evaluation"), f"{f} imports {m}"
                assert not m.startswith("asr.pipeline"), f"{f} imports {m}"
                assert not m.startswith("asr.intake"), f"{f} imports {m}"   # curator side (sees fixes)
                # curator side of the learning cycle (reads evaluations and lesson evidence); the agent
                # only reads the agent-safe experience snapshot through asr.agent.experience
                for curator in ("asr.skills.evolution", "asr.skills.experience", "asr.skills.assessment",
                                "asr.records"):
                    assert not m.startswith(curator), f"{f} imports {m}"


def test_agent_side_never_mentions_oracle_paths():
    for f in _files():
        text = f.read_text(encoding="utf-8")
        assert "fix_revision" not in text, f
        assert "layout().oracle" not in text, f
        assert "layout().intake" not in text, f


def test_task_agent_view_has_no_fix_information(tmp_path):
    from asr.config import load_task
    t = load_task(Path(__file__).resolve().parents[1] / "tasks" / "anyio-tempdir-cleanup-cancel")
    view = str(t.agent_view())
    assert "f6a15f6" not in view and "checkpoint_if_cancelled" not in view


def test_intake_package_is_curator_side_only():
    """asr.intake reads fixes; nothing except the CLI/web front-ends may import it."""
    allowed = {"cli.py", "web/server.py", "web/intake_api.py"}
    for f in SRC.rglob("*.py"):
        rel = f.relative_to(SRC).as_posix()
        if rel.startswith("intake/") or rel in allowed:
            continue
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                assert not any(m.startswith("asr.intake") for m in mods), f"{rel} imports {mods}"


def test_generated_task_files_carry_no_fix_information():
    """Every intake-generated task.toml must be free of its own fix commit and PR reference."""
    import json
    root = Path(__file__).resolve().parents[1]
    for rec_path in (root / "intake" / "tasks").glob("*/intake.json"):
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        text = (root / "tasks" / rec["id"] / "task.toml").read_text(encoding="utf-8")
        fix = rec["source"]["ref"]
        assert fix[:7] not in text, rec["id"]
        pr = rec["source"]["details"].get("pr")
        if pr:
            assert f"#{pr}" not in text and f"/pull/{pr}" not in text, rec["id"]
