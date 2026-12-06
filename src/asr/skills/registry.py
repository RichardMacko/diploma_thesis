"""Skill registry.

A skill is a directory ``skills/<name>/`` with

* ``SKILL.md``      - frontmatter (name, version, description, stages, applies_when, priority) + body
* ``CHANGELOG.md``  - every version with the experiment / lesson that motivated it
* ``*.toml``        - optional structured data the engine consumes (strategy catalogues, ...)
* ``history/<version>/`` - snapshots of previous versions (created by ``asr skills apply``)

Selection is explicit and recorded: each selected skill carries the reasons it matched.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from asr.paths import layout
from asr.skills.frontmatter import split_frontmatter
from asr.util import sha256_text


@dataclass
class Skill:
    name: str
    version: str
    description: str
    stages: list[str]
    applies_when: dict[str, Any]
    priority: int
    body: str
    path: Path
    sha256: str

    def data(self, filename: str) -> dict[str, Any]:
        """Structured data shipped with the skill (from the same version directory)."""
        p = self.path / filename
        if not p.exists():
            return {}
        return tomllib.loads(p.read_text(encoding="utf-8"))

    def ref(self) -> dict[str, str]:
        return {"name": self.name, "version": self.version, "sha256": self.sha256[:16]}

    def prompt_block(self) -> str:
        return f"<skill name=\"{self.name}\" version=\"{self.version}\">\n{self.body.strip()}\n</skill>"


@dataclass
class SkillSelection:
    stage: str
    selected: list[tuple[Skill, list[str]]] = field(default_factory=list)
    rejected: list[tuple[str, str]] = field(default_factory=list)

    @property
    def skills(self) -> list[Skill]:
        return [s for s, _ in self.selected]

    def to_dict(self) -> dict[str, Any]:
        return {"stage": self.stage,
                "selected": [{**s.ref(), "reasons": r} for s, r in self.selected],
                "rejected": [{"name": n, "reason": r} for n, r in self.rejected]}

    def prompt(self) -> str:
        return "\n\n".join(s.prompt_block() for s in self.skills)


def load_skill(path: Path) -> Skill:
    text = (path / "SKILL.md").read_text(encoding="utf-8")
    meta, body = split_frontmatter(text)
    return Skill(name=str(meta.get("name", path.name)), version=str(meta.get("version", "0.0.0")),
                 description=str(meta.get("description", "")), stages=list(meta.get("stages") or []),
                 applies_when=dict(meta.get("applies_when") or {}), priority=int(meta.get("priority", 0)),
                 body=body, path=path, sha256=sha256_text(text))


class SkillRegistry:
    def __init__(self, root: Path | None = None, overrides: dict[str, str] | None = None,
                 disabled: list[str] | None = None):
        self.root = root or layout().skills
        self.overrides = overrides or {}
        self.disabled = set(disabled or [])
        self.skills: dict[str, Skill] = {}
        for d in sorted(self.root.iterdir()) if self.root.exists() else []:
            if not (d / "SKILL.md").exists():
                continue
            skill = load_skill(d)
            want = self.overrides.get(skill.name)
            if want and want != skill.version:
                hist = d / "history" / want
                if not (hist / "SKILL.md").exists():
                    raise FileNotFoundError(f"skill {skill.name} has no version {want}")
                skill = load_skill(hist)
            self.skills[skill.name] = skill

    def get(self, name: str) -> Skill | None:
        if name in self.disabled:
            return None
        return self.skills.get(name)

    def versions(self) -> dict[str, str]:
        return {n: s.version for n, s in self.skills.items() if n not in self.disabled}

    def manifest(self) -> list[dict[str, str]]:
        return [s.ref() for n, s in sorted(self.skills.items()) if n not in self.disabled]

    def select(self, stage: str, features: dict[str, Any]) -> SkillSelection:
        """Rule-based applicability check against repository/bug features.

        ``features``: frameworks (set), keywords (set of words from the bug report),
        resources (set), interruption_types (set).
        """
        sel = SkillSelection(stage)
        scored = []
        for name, skill in sorted(self.skills.items()):
            if name in self.disabled:
                sel.rejected.append((name, "disabled by run configuration (ablation)"))
                continue
            if stage not in skill.stages:
                continue
            reasons, ok = [f"declares stage '{stage}'"], True
            score = skill.priority
            for key, wanted in skill.applies_when.items():
                wanted_set = {str(w).lower() for w in (wanted if isinstance(wanted, list) else [wanted])}
                have = {str(h).lower() for h in features.get(key, set())}
                hits = sorted(wanted_set & have)
                if key in ("frameworks",) and not hits:
                    ok = False
                    reasons.append(f"no matching {key} (needs one of {sorted(wanted_set)})")
                    break
                if hits:
                    score += len(hits)
                    reasons.append(f"{key} match: {', '.join(hits)}")
            if ok:
                scored.append((score, skill, reasons))
            else:
                sel.rejected.append((name, "; ".join(reasons[1:])))
        for score, skill, reasons in sorted(scored, key=lambda t: (-t[0], t[1].name)):
            sel.selected.append((skill, reasons + [f"score={score}"]))
        return sel
