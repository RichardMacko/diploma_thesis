from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from asr.agent.experience import Experience
from asr.config import RunConfig, Task
from asr.events import EventLog
from asr.execution.pytest_runner import PytestRunner
from asr.llm.base import Transcript
from asr.skills.registry import SkillRegistry, SkillSelection
from asr.util import write_json, write_text
from asr.workspace.sandbox import Sandbox

SYSTEM_PROMPT = (
    "You are a senior Python engineer specialising in asynchronous programming (asyncio, anyio, trio) "
    "and interruption safety: cancellation, timeouts, exceptions and early close. You are one stage of an "
    "automated research pipeline. You only see the material given in the prompt; you cannot run code. "
    "Be precise, separate facts from hypotheses, and answer strictly in the output format requested."
)


@dataclass
class AgentContext:
    task: Task
    sandbox: Sandbox
    baseline: Sandbox
    runner: PytestRunner
    llm: Transcript
    skills: SkillRegistry
    config: RunConfig
    log: EventLog
    out: Path
    features: dict[str, Any] = field(default_factory=dict)
    record: dict[str, Any] = field(default_factory=dict)
    selections: dict[str, dict] = field(default_factory=dict)
    experience: Experience | None = None      # guidance from earlier experiments (None: off / no snapshot)
    analysis_model: dict[str, Any] | None = None

    def ask(self, purpose: str, prompt: str) -> str:
        text = self.llm.complete(SYSTEM_PROMPT, prompt, purpose).text
        if self.experience is not None and "<experience version=" in prompt:
            shown = re.findall(r"^- \[([A-Za-z0-9_.-]+);", prompt.split("<experience version=", 1)[1].split("</experience>", 1)[0], re.M)
            use = self.experience.note_use(purpose, text, shown)
            if use:
                self.log.info(f"experience ({purpose}): used {[u['id'] for u in use['used']] or 'none'}, "
                              f"ignored {[u['id'] for u in use['ignored']] or 'none'}", purpose)
        return text

    def select_skills(self, stage: str) -> SkillSelection:
        sel = self.skills.select(stage, self.features)
        if self.experience is not None:
            sel.guidance = self.experience.guidance(stage, self.features, self.analysis_model)
            sel.guidance_block = self.experience.prompt_block(sel.guidance)
            if sel.guidance:
                self.experience.record(stage, [{k: g[k] for k in ("id", "code", "confidence", "relevance", "why")}
                                               | {"used_for": "prompt guidance"} for g in sel.guidance])
                omitted = self.experience.omitted.get(stage) or []
                self.log.info(f"experience for '{stage}': {len(sel.guidance)} entries shown, the model decides which "
                              f"apply ({', '.join(g['id'] for g in sel.guidance)})"
                              + (f"; {len(omitted)} left out (budget)" if omitted else ""), stage)
        self.selections[stage] = sel.to_dict()
        names = ", ".join(f"{s.name}@{s.version}" for s in sel.skills) or "none"
        self.log.info(f"skills for '{stage}': {names}", stage, selection=sel.to_dict())
        return sel

    def save(self, rel: str, content: Any) -> str:
        p = self.out / rel
        if isinstance(content, str):
            write_text(p, content)
        else:
            write_json(p, content)
        return rel
