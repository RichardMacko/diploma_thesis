"""Intake phase F3: bug descriptions from GitHub issues, changelogs and a model, redaction of fix
references, and the model-based leakage check. GitHub is replaced by a fake transport and the
model by the scripted provider; git, sandboxes and pytest runs are real (toy repository)."""
import json

import pytest

from asr.config import load_task
from asr.intake import describe, service
from asr.intake.github import GitHub, GitHubError, linked_issues
from asr.intake.repos import load_repo
from asr.llm.scripted import ScriptedProvider
from test_intake import toy  # noqa: F401 - fixture

SLUG = "owner/toy"


class FakeTransport:
    def __init__(self, routes: dict[str, tuple[int, object]]):
        self.routes = routes
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, url, headers):
        self.calls.append((url, headers))
        path = url.split("api.github.com", 1)[1]
        status, body = self.routes.get(path, (404, {"message": "Not Found"}))
        return status, json.dumps(body).encode()


def _routes(fix_sha):
    return {
        "/repos/owner/toy/pulls/7": (200, {"number": 7, "title": "Release the slot in a finally block",
                                           "body": "<!-- template: Fixes #123 -->\r\nThis adds try/finally around "
                                                   "the job.\r\n\r\nFixes #2, fixes #3"}),
        "/repos/owner/toy/issues/2": (200, {"number": 2, "title": "old", "body": "old issue",
                                            "closed_at": "2001-01-01T00:00:00Z"}),
        "/repos/owner/toy/issues/123": (200, {"number": 123, "title": "template example", "body": "x"}),
        "/repos/owner/toy/issues/3": (200, {
            "number": 3, "html_url": "https://github.com/owner/toy/issues/3", "title": "Pool slot lost after cancel",
            "labels": [{"name": "bug"}],
            "body": "<!-- please fill the template -->\r\nWhen a job is cancelled the pool never gets its slot back.\r\n"
                    f"Seems related to {fix_sha[:10]} and #7.\n\nExpected: available == 1 after cancellation."}),
    }


def test_redaction_of_fix_references():
    fix = {"sha": "f6a15f617a2f8b2220ae07581b1a31a8400a743c", "pr": 1316, "github": "agronholm/anyio"}
    text = ("Fixed ``TemporaryDirectory.cleanup()`` not removing the directory "
            "(`#1316 <https://github.com/agronholm/anyio/pull/1316>`_; PR by @agronholm) see f6a15f617a and #1300")
    out, notes = describe.redact(describe._rst_to_text(text), fix)
    assert "1316" not in out and "f6a15f6" not in out and "PR by" not in out
    assert "#1300" in out and "`TemporaryDirectory.cleanup()`" in out
    assert notes == ["fix commit id removed", "reference to the fix PR #1316 removed", "contributor credits removed"]


def test_linked_issues():
    body = "Fixes #12, closes owner/toy#13, resolves other/repo#14, see https://github.com/owner/toy/issues/15 and #16"
    assert linked_issues(body, "owner/toy") == [12, 13, 15]


def test_github_client_cache_token_and_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secretvalue")
    t = FakeTransport({"/repos/o/r/issues/1": (200, {"title": "x"}), "/repos/o/r/issues/2": (403, {})})
    gh = GitHub(cache_dir=tmp_path / "cache", fetch=t)
    assert gh.issue("o/r", 1) == {"title": "x"} and gh.issue("o/r", 1) == {"title": "x"}
    assert len(t.calls) == 1                                         # second call from the cache
    assert t.calls[0][1]["Authorization"] == "Bearer ghp_secretvalue" and t.calls[0][1]["User-Agent"] == "asr-intake"
    assert all("ghp_secretvalue" not in p.read_text() for p in (tmp_path / "cache").iterdir())
    assert gh.issue("o/r", 99) is None                               # 404
    with pytest.raises(GitHubError, match="rate limit"):
        gh.issue("o/r", 2)


def _with_slug():
    rec = load_repo("toy")
    rec.github = SLUG
    rec.save()


def test_issue_description_is_redacted_and_links_stay_hidden(toy):  # noqa: F811
    _with_slug()
    gh = GitHub(fetch=FakeTransport(_routes(toy["fix"])))
    data = service.create_task("toy", toy["fix"], task_id="toy-desc", reruns=1, github=gh)
    d = data["description"]
    assert d["source"] == "issue" and d["title"] == "Pool slot lost after cancel"   # not #123 (comment), not #2 (closed earlier)
    assert "\r" not in d["report"]
    assert "template" not in d["report"] and toy["fix"][:10] not in d["report"] and "#7" not in d["report"]
    assert data["links"]["issue"] == "https://github.com/owner/toy/issues/3"
    task_text = (toy["root"] / "tasks" / "toy-desc" / "task.toml").read_text(encoding="utf-8")
    assert "issues/3" not in task_text and "#3" not in task_text          # the agent cannot look up the issue
    assert load_task("toy-desc").bug_source == "issue"
    assert [a["source"] for a in d["alternatives"]] == ["changelog"]
    assert any("redacted automatically" in u for u in data["uncertainties"])
    assert not data["leakage"]["blocking"]
    # the PR body (which describes the fix) is never used as description
    assert "finally" not in d["report"]


def test_changelog_fallback_and_switching(toy):  # noqa: F811
    data = service.create_task("toy", toy["fix"], task_id="toy-cl", reruns=1)     # no GitHub slug: no issue
    d = data["description"]
    assert d["source"] == "changelog" and d["title"].startswith("Pool.run() leaking a slot")
    assert "changelog" in d["report"]
    assert any("changelog entry" in u for u in data["uncertainties"])
    with pytest.raises(service.IntakeError, match="no issue"):
        service.use_description("toy-cl", "issue")


def test_model_description_and_model_leakage_check(toy):  # noqa: F811
    prov = ScriptedProvider({
        "describe-bug": ['{"title": "Pool loses capacity when a running job is cancelled", '
                         '"report": "Cancel a task while Pool.run() awaits the job; afterwards available stays 0 '
                         'instead of 1 (see #7)."}'],
        "check-leakage": ['{"verdict": "none", "findings": []}',
                          '{"verdict": "hint", "findings": [{"quote": "finally", "reason": "names the mechanism"}]}'],
    })
    data = service.create_task("toy", toy["fix"], task_id="toy-model", reruns=1, describe_with="model", provider=prov)
    d = data["description"]
    assert d["source"] == "model" and "#7" not in d["report"]
    describe_prompt = next(p for purpose, p in prov.requests if purpose == "describe-bug")
    assert "test_cancel_releases_slot" not in describe_prompt          # hidden test names never reach the model
    assert d["model_leakage"]["verdict"] == "none"
    assert not any("stale" in f["message"] for f in data["leakage"]["findings"])
    assert any(f["field"] == "model" and f["severity"] == "info" for f in data["leakage"]["findings"])
    llm_dir = toy["root"] / "intake" / "tasks" / "toy-model" / "llm"
    assert len(list(llm_dir.rglob("*-describe-bug.json"))) == 1
    # editing the description makes the model verdict stale -> warning until re-checked
    data = service.update_draft("toy-model", report="Cancelling Pool.run() leaks a slot; use finally.")
    assert any("stale" in f["message"] for f in data["leakage"]["findings"])
    data = service.check_leakage_model("toy-model", prov)
    assert data["description"]["model_leakage"]["verdict"] == "hint"
    assert any(f["field"] == "model" and f["severity"] == "warn" for f in data["leakage"]["findings"])
    with pytest.raises(service.IntakeError, match="acknowledged"):
        service.approve("toy-model")
    assert service.approve("toy-model", acknowledge_warnings=True)["status"] == "ready"


def test_manual_description_and_unusable_model_output(toy):  # noqa: F811
    data = service.create_task("toy", toy["fix"], task_id="toy-man", title="Slot leak", report="It leaks.", reruns=1)
    assert data["description"]["source"] == "manual" and data["description"]["alternatives"] == []
    prov = ScriptedProvider({"describe-bug": ["I cannot help with that."]})
    with pytest.raises(service.IntakeError, match="no usable description"):
        service.describe_task("toy-man", "model", provider=prov)
    data = service.describe_task("toy-man", "changelog")
    assert data["description"]["source"] == "changelog"
