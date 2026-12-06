"""Deterministic scripted provider for the framework's own tests (never used for experiments)."""
from __future__ import annotations

from typing import Callable

from asr.llm.base import LLMProvider, LLMResponse


class ScriptedProvider(LLMProvider):
    name = "scripted"

    def __init__(self, script: dict[str, list[str | Callable[[str], str]]]):
        super().__init__("scripted")
        self.script = {k: list(v) for k, v in script.items()}
        self.requests: list[tuple[str, str]] = []

    def complete(self, system: str, prompt: str, purpose: str) -> LLMResponse:
        self.requests.append((purpose, prompt))
        queue = self.script.get(purpose)
        if not queue:
            raise RuntimeError(f"scripted provider has no response for '{purpose}'")
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        text = item(prompt) if callable(item) else item
        return LLMResponse(text=text, provider=self.name, model="scripted", cost_usd=0.0)
