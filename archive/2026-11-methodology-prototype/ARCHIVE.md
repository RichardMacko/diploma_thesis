# Archived: methodology prototype (Nov 2026)

The first, mostly documentation-based version of the framework (Kilo agent instructions, generic
skills, workflow description, Strategy Memory as one JSONL file, experiment protocols) and the
sqlite-utils #439 experiment. Superseded by the executable framework in `src/asr/` (Dec 2026).

Kept for provenance and for reuse of text in the thesis (`docs/research-design.md` has the
terminology and threats-to-validity sections).

- `evidence/sqlite-utils-issue-439.patch` - the previously uncommitted fix + tests from the removed
  `repos/sqlite-utils` submodule, against `sqlite-utils-issue-439.base-revision`.
- `strategy-memory/experiences.jsonl` - the single recorded experience (sqlite-utils).
- `repos-README.md` - former `repos/README.md` (BugsInPy and sqlite-utils submodules, both removed).

Nothing in the active framework imports or reads this directory.
