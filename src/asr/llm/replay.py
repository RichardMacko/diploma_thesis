"""Replay the recorded LLM responses of an earlier run, in order.

Used to re-execute an experiment deterministically (e.g. after an engine change or on a
different machine). Everything else - sandboxes, test runs, mutants, evaluation - executes
for real. Run records label the provider as ``replay`` with the source run id.
"""
from __future__ import annotations

from pathlib import Path

from asr.llm.base import LLMProvider, LLMResponse, load_transcript


class ReplayProvider(LLMProvider):
    name = "replay"

    def __init__(self, llm_dir: Path):
        super().__init__(None)
        self.source = llm_dir
        self.items = load_transcript(llm_dir)
        if not self.items:
            raise ValueError(f"no recorded LLM calls in {llm_dir}")
        self.i = 0

    def complete(self, system: str, prompt: str, purpose: str) -> LLMResponse:
        if self.i >= len(self.items):
            raise RuntimeError(f"replay exhausted: run asked for call {self.i + 1} ({purpose})")
        item = self.items[self.i]
        self.i += 1
        if item["purpose"] != purpose:
            raise RuntimeError(f"replay diverged at call {self.i}: recorded '{item['purpose']}', "
                               f"requested '{purpose}'")
        r = item["response"]
        return LLMResponse(text=r["text"], provider=f"replay", model=r["model"], cost_usd=0.0,
                           seconds=0.0, meta={"replayed_from": str(self.source), "call": self.i,
                                              "original_provider": r["provider"]})

    def describe(self):
        return {"provider": "replay", "model": self.items[0]["response"]["model"], "source": str(self.source)}
