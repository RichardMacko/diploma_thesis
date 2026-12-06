"""Claude API provider (official ``anthropic`` SDK; optional extra: ``pip install -e .[anthropic]``).

Credentials are resolved by the SDK (ANTHROPIC_API_KEY or an ``ant auth login`` profile);
they are never logged. Server-side refusal fallback is enabled by default.
"""
from __future__ import annotations

import time

from asr.llm.base import LLMProvider, LLMResponse

# $ per 1M tokens (input, output) for cost accounting in experiment records
_PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "high"):
        super().__init__(model)
        try:
            import anthropic  # noqa: F401
        except ImportError as exc:
            raise RuntimeError("the 'anthropic' package is not installed: pip install -e .[anthropic]") from exc
        import anthropic
        self.client = anthropic.Anthropic()
        self.effort = effort

    def complete(self, system: str, prompt: str, purpose: str) -> LLMResponse:
        t0 = time.monotonic()
        with self.client.beta.messages.stream(
            model=self.model, max_tokens=32000, system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        ) as stream:
            msg = stream.get_final_message()
        if msg.stop_reason == "refusal":
            raise RuntimeError(f"model refused the '{purpose}' request")
        text = "".join(b.text for b in msg.content if b.type == "text")
        usage = msg.usage
        cost = None
        if msg.model in _PRICES:
            pin, pout = _PRICES[msg.model]
            cost = round((usage.input_tokens * pin + usage.output_tokens * pout) / 1e6, 6)
        return LLMResponse(text=text, provider=self.name, model=msg.model, cost_usd=cost,
                           input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
                           seconds=round(time.monotonic() - t0, 2),
                           meta={"stop_reason": msg.stop_reason, "effort": self.effort})
