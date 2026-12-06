import pytest

from asr.llm.parsing import EditError, apply_edits, extract_code, extract_json
from asr.util import redact


def test_extract_json_fenced_and_bare():
    assert extract_json('text\n```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('prefix {"a": {"b": "}"}} suffix') == {"a": {"b": "}"}}


def test_extract_code_prefers_longest_python_block():
    t = "```python\nx=1\n```\nand\n```python\ndef f():\n    pass\n```"
    assert extract_code(t).startswith("def f")


def test_apply_edits_requires_unique_match():
    files = {"a.py": "x = 1\ny = 1\n"}
    assert apply_edits(files, [{"file": "a.py", "search": "x = 1", "replace": "x = 2"}])["a.py"] == "x = 2\ny = 1\n"
    with pytest.raises(EditError):
        apply_edits(files, [{"file": "a.py", "search": "= 1", "replace": "= 2"}])
    with pytest.raises(EditError):
        apply_edits(files, [{"file": "b.py", "search": "x", "replace": "y"}])


def test_redaction(monkeypatch):
    monkeypatch.setenv("MY_API_KEY", "supersecretvalue123")
    out = redact("key=supersecretvalue123 and sk-ant-abcdefghijklmnop and Authorization: Bearer abc.def")
    assert "supersecretvalue123" not in out and "sk-ant-abcdefghijklmnop" not in out and "abc.def" not in out
