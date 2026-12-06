"""Minimal GitHub REST client for intake phase F3 (curator side).

* Unauthenticated by default (60 requests/hour). ``GITHUB_TOKEN`` from the environment is used
  when present; it is never written anywhere (not to records, caches or logs).
* Responses are cached in the git-ignored workspace (``workspace/projects/<p>/intake/github/``),
  so re-creating a draft does not hit the API again.
* A generic User-Agent is sent; no user or project information leaves the machine except the
  public repository path being queried.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from asr.util import sha256_text

API = "https://api.github.com"
Fetch = Callable[[str, dict[str, str]], tuple[int, bytes]]


class GitHubError(Exception):
    pass


def _urlopen(url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:   # noqa: S310 - fixed https host
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read() if exc.fp else b""


class GitHub:
    def __init__(self, cache_dir: Path | None = None, fetch: Fetch | None = None, offline: bool = False):
        self.cache_dir = cache_dir
        self.fetch = fetch or _urlopen
        self.offline = offline
        self.requests = 0

    def _headers(self) -> dict[str, str]:
        h = {"Accept": "application/vnd.github+json", "User-Agent": "asr-intake",
             "X-GitHub-Api-Version": "2022-11-28"}
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            h["Authorization"] = f"Bearer {token}"
        return h

    def get(self, path: str) -> Any | None:
        """JSON of ``GET {API}{path}``; ``None`` for 404/410. Raises GitHubError for other failures."""
        cache = self.cache_dir / f"{sha256_text(path)[:24]}.json" if self.cache_dir else None
        if cache and cache.exists():
            data = json.loads(cache.read_text(encoding="utf-8"))
            return data["body"]
        if self.offline:
            return None
        self.requests += 1
        status, raw = self.fetch(API + path, self._headers())
        if status in (404, 410):
            body = None
        elif status == 200:
            body = json.loads(raw.decode("utf-8") or "null")
        elif status in (403, 429):
            raise GitHubError(f"GitHub API rate limit or access denied ({status}) for {path}; "
                              "set GITHUB_TOKEN to raise the limit, or describe the bug by hand")
        else:
            raise GitHubError(f"GitHub API returned {status} for {path}")
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"path": path, "status": status, "body": body}), encoding="utf-8")
        return body

    def pull(self, slug: str, number: int) -> dict[str, Any] | None:
        return self.get(f"/repos/{slug}/pulls/{number}")

    def issue(self, slug: str, number: int) -> dict[str, Any] | None:
        return self.get(f"/repos/{slug}/issues/{number}")

    def commit_pulls(self, slug: str, sha: str) -> list[dict[str, Any]]:
        return self.get(f"/repos/{slug}/commits/{sha}/pulls") or []


_CLOSING = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s+(?:([\w.-]+/[\w.-]+))?#(\d+)", re.I)
_ISSUE_URL = re.compile(r"github\.com/([\w.-]+/[\w.-]+)/issues/(\d+)")


def linked_issues(text: str, slug: str) -> list[int]:
    """Issues a PR / commit message declares as fixed (closing keywords, issue URLs of this repo)."""
    out: list[int] = []
    for m in _CLOSING.finditer(text or ""):
        if m.group(1) in (None, slug):
            out.append(int(m.group(2)))
    for m in _ISSUE_URL.finditer(text or ""):
        if m.group(1).lower() == slug.lower():
            out.append(int(m.group(2)))
    return list(dict.fromkeys(out))
