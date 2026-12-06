from __future__ import annotations

import abc
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from asr.util import read_json, sha256_text, write_json


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    cost_usd: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    seconds: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)


class LLMProvider(abc.ABC):
    name = "abstract"

    def __init__(self, model: str | None = None):
        self.model = model

    @abc.abstractmethod
    def complete(self, system: str, prompt: str, purpose: str) -> LLMResponse: ...

    def describe(self) -> dict[str, Any]:
        return {"provider": self.name, "model": self.model}


class Transcript:
    """Records every LLM call of a run as ``llm/NNN-<purpose>.json``."""

    def __init__(self, provider: LLMProvider, directory: Path, log=None):
        self.provider = provider
        self.dir = directory
        self.dir.mkdir(parents=True, exist_ok=True)
        self.calls: list[dict[str, Any]] = []
        self.log = log

    def complete(self, system: str, prompt: str, purpose: str) -> LLMResponse:
        n = len(self.calls) + 1
        t0 = time.monotonic()
        resp = self.provider.complete(system, prompt, purpose)
        resp.seconds = resp.seconds or round(time.monotonic() - t0, 2)
        name = f"{n:03d}-{purpose}.json"
        write_json(self.dir / name, {"n": n, "purpose": purpose, "system": system, "prompt": prompt,
                                     "prompt_sha256": sha256_text(system + prompt),
                                     "response": asdict(resp)})
        entry = {"n": n, "purpose": purpose, "file": name, "provider": resp.provider, "model": resp.model,
                 "cost_usd": resp.cost_usd, "input_tokens": resp.input_tokens,
                 "output_tokens": resp.output_tokens, "seconds": resp.seconds}
        self.calls.append(entry)
        if self.log:
            cost = f", ${resp.cost_usd:.4f}" if resp.cost_usd is not None else ""
            self.log(f"LLM call {n} ({purpose}) via {resp.provider}/{resp.model}: {resp.seconds:.0f}s{cost}")
        return resp

    def totals(self) -> dict[str, Any]:
        costs = [c["cost_usd"] for c in self.calls if c["cost_usd"] is not None]
        return {"calls": len(self.calls), "cost_usd": round(sum(costs), 4) if costs else None,
                "seconds": round(sum(c["seconds"] or 0 for c in self.calls), 1),
                "models": sorted({c["model"] for c in self.calls if c["model"]})}


def load_transcript(directory: Path) -> list[dict[str, Any]]:
    return [read_json(p) for p in sorted(directory.glob("[0-9][0-9][0-9]-*.json"))]


def make_provider(name: str, model: str | None = None, replay_dir: Path | None = None) -> LLMProvider:
    if name == "claude-code":
        from asr.llm.claude_code import ClaudeCodeProvider
        return ClaudeCodeProvider(model or "sonnet")
    if name == "anthropic":
        from asr.llm.anthropic_api import AnthropicProvider
        return AnthropicProvider(model or "claude-opus-5-5")
    if name == "replay":
        from asr.llm.replay import ReplayProvider
        if replay_dir is None:
            raise ValueError("replay provider needs a source run (--replay RUN_ID)")
        return ReplayProvider(replay_dir)
    raise ValueError(f"unknown LLM provider {name!r} (claude-code | anthropic | replay)")
