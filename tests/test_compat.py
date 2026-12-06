"""The intake extension must not change the existing task, its Docker image or recorded runs."""
from pathlib import Path

from asr.config import Environment, load_task
from asr.util import short_hash

ROOT = Path(__file__).resolve().parents[1]
ANYIO_IMAGE_HASH = "cc45a4b8df96"   # asr-env tag used by demo-anyio-1/2 and the ablation run (2026-12-06)


def test_existing_anyio_task_loads_unchanged():
    t = load_task(ROOT / "tasks" / "anyio-tempdir-cleanup-cancel")
    assert (t.status, t.mode, t.split) == ("ready", "historical", "development")
    assert t.hints_policy == "oracle-files" and t.bug_source == "manual"
    assert t.revision.startswith("623a4806") and t.source_hints == ["src/anyio/_core/_tempfile.py"]


def test_existing_anyio_image_tag_is_unchanged():
    t = load_task(ROOT / "tasks" / "anyio-tempdir-cleanup-cancel")
    assert short_hash(t.environment.spec()) == ANYIO_IMAGE_HASH


def test_new_environment_fields_enter_the_spec_only_when_used():
    assert Environment().spec() == {"base_image": "python:3.12-slim", "pip": []}
    assert Environment(install="editable").spec()["install"] == "editable"


def test_manual_oracle_is_untouched():
    text = (ROOT / "oracle" / "anyio-tempdir-cleanup-cancel" / "oracle.toml").read_text(encoding="utf-8")
    assert 'fix_revision = "f6a15f617a2f8b2220ae07581b1a31a8400a743c"' in text
    assert "generated_by" not in text


def test_task_without_new_fields_defaults_to_ready(tmp_path):
    (tmp_path / "task.toml").write_text(
        'id = "x"\nproject = "p"\n[repository]\nurl = "u"\nrevision = "r"\n[bug]\ntitle = "t"\nreport = "r"\n')
    t = load_task(tmp_path)
    assert (t.status, t.mode, t.hints_policy, t.bug_source) == ("ready", "historical", "unspecified", "manual")
