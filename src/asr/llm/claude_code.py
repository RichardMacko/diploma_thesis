"""Claude Code in headless mode (``claude -p``) as a plain completion endpoint.

The model gets NO tools (``--tools ""``), no project settings, skills, hooks or MCP servers
(``--setting-sources "" --strict-mcp-config``), and no session persistence: the framework
alone decides what context the model sees. Authentication is whatever the local Claude Code
installation uses; no key passes through the framework.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time

from asr.llm.base import LLMProvider, LLMResponse


def find_claude() -> str:
    for cand in (os.environ.get("ASR_CLAUDE_BIN"), os.environ.get("CLAUDE_CODE_EXECPATH"),
                 shutil.which("claude")):
        if cand and os.path.exists(cand):
            return cand
    raise RuntimeError("Claude Code executable not found; set ASR_CLAUDE_BIN")


class ClaudeCodeProvider(LLMProvider):
    name = "claude-code"

    def __init__(self, model: str | None = "sonnet", timeout: float = 600, retries: int = 2):
        super().__init__(model)
        self.timeout = timeout
        self.retries = retries
        self.binary = find_claude()

    def complete(self, system: str, prompt: str, purpose: str) -> LLMResponse:
        cmd = [self.binary, "-p", "--output-format", "json", "--tools", "", "--system-prompt", system,
               "--no-session-persistence", "--setting-sources", "", "--strict-mcp-config"]
        if self.model:
            cmd += ["--model", self.model]
        last_err = ""
        for attempt in range(self.retries + 1):
            t0 = time.monotonic()
            try:
                proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", timeout=self.timeout)
            except subprocess.TimeoutExpired:
                last_err = f"timeout after {self.timeout}s"
                continue
            secs = round(time.monotonic() - t0, 2)
            try:
                data = json.loads(proc.stdout)
            except json.JSONDecodeError:
                last_err = f"rc={proc.returncode} non-JSON output: {proc.stdout[-500:]} {proc.stderr[-500:]}"
                continue
            if data.get("is_error"):
                last_err = f"Claude Code error: {str(data.get('result'))[:500]}"
                continue
            usage = data.get("usage") or {}
            mu = data.get("modelUsage") or {}
            # Claude Code also runs a small auxiliary model; report the requested one (full usage in meta)
            named = [m for m in mu if self.model and self.model.lower() in m.lower()]
            main = named[0] if named else max(mu, key=lambda m: (mu[m] or {}).get("costUSD", 0), default=None)
            return LLMResponse(
                text=data.get("result") or "", provider=self.name,
                model=main or (self.model or "default"),
                cost_usd=data.get("total_cost_usd"),
                input_tokens=(usage.get("input_tokens") or 0) + (usage.get("cache_read_input_tokens") or 0)
                + (usage.get("cache_creation_input_tokens") or 0),
                output_tokens=usage.get("output_tokens"), seconds=secs,
                meta={"attempt": attempt + 1, "model_alias": self.model, "model_usage": mu,
                      "session_id": data.get("session_id"),
                      "num_turns": data.get("num_turns")})
        raise RuntimeError(f"LLM call '{purpose}' failed after {self.retries + 1} attempts: {last_err}")
