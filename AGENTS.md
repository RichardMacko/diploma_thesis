# Guide for coding agents working on this repository

This repository is the **framework** of a diploma thesis, not a target project.

- Engine code: `src/asr/` (standard library only). CLI: `asr`. Tests: `pytest` (`tests/`).
- Run the test-suite after every change: `.venv/Scripts/python -m pytest` (Windows) / `.venv/bin/python -m pytest`.
- Never put target-repository code into this repository; targets live in `workspace/` (git-ignored).
- Never let agent-side modules (`asr.agent`, `asr.llm`, `asr.mutation`, `asr.skills.registry`,
  `asr.execution`, `asr.workspace`, `asr.config`) import `asr.evaluation` or read `oracle/`.
  `tests/test_isolation.py` enforces this. The same holds for `asr.intake` (curator side, reads fixes)
  and `intake/`; only `asr.cli` and `asr.web` may import `asr.intake`.
- Skills in `skills/` are experiment inputs: changing one changes results. Bump the version and add
  a CHANGELOG entry (or use `asr skills propose` -> `assess` -> `decide` -> `apply`, see
  `docs/skill-evaluation.md`). Never apply a proposal without a human decision.
- The experience (`knowledge/experience.md`) is an experiment input too: runs record its version
  and keep a copy; assessments pin one (default: off) for both arms. Only a human adds to it
  (`asr review`); never add entries automatically and never put lesson evidence into it.
- Adding a mutation operator: one class in `src/asr/mutation/operators.py` decorated with
  `@register`, plus a test in `tests/test_operators.py` and an entry in
  `skills/test-evaluation-mutation/improvement-strategies.toml`.
- Adding a task: prefer `asr task create` (see `docs/intake.md`), which verifies the oracle by
  execution and creates a draft that a human approves. Hand-written tasks: `tasks/<id>/task.toml`
  (agent-visible, no fix information) and `oracle/<id>/oracle.toml` (hidden); verify the hidden
  tests fail on buggy and pass on the fix. Never overwrite an existing oracle.
- Do not write secrets into files; the framework redacts known patterns but do not rely on it.
