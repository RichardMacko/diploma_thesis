"""The web UI starts runs through the same CLI, including the experience mode (no real run is started)."""
from types import SimpleNamespace

import pytest

from asr.web import server


@pytest.fixture
def launched(isolated_layout, monkeypatch):
    calls = []
    monkeypatch.setattr(server, "list_tasks", lambda: [SimpleNamespace(id="toy-task", status="ready")])
    monkeypatch.setattr(server.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd) or SimpleNamespace())
    return calls


def test_experience_mode_is_passed_to_the_run(launched):
    server.start_run({"task": "toy-task"})
    server.start_run({"task": "toy-task", "experience": "off"})
    server.start_run({"task": "toy-task", "experience": "E-2026-12-07-8c1c117120"})
    modes = [cmd[cmd.index("--experience") + 1] for cmd in launched]
    assert modes == ["latest", "off", "E-2026-12-07-8c1c117120"]


def test_bad_experience_values_are_refused(launched):
    for bad in ("../knowledge", "latest; rm -rf /", "E-x y"):
        with pytest.raises(ValueError):
            server.start_run({"task": "toy-task", "experience": bad})
    assert launched == []
