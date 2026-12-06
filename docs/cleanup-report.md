# Cleanup report (2026-12-06)

Every item was checked for dependencies (`grep` over the repository and Kilo configuration)
before it was moved or removed. Nothing executable depended on any removed item.

| Item | Classification | Action | Reason |
|---|---|---|---|
| `adaptive-software-repair/` (framework docs, workflow, protocols) | Archive | `git mv` -> `archive/2026-11-methodology-prototype/` (history kept) | Superseded by executable framework; text reusable in thesis |
| Old skills (code-repair, environment-setup, mutation-testing, repository-analysis, repository-onboarding, strategy-memory, test-generation) | Archive + Refactor | archived; replaced by 7 versioned domain skills in `skills/` | Generic, unversioned, not machine-selectable |
| `skills/mutation-testing/references/cosmic-ray.md` (untracked) | Archive | moved with the old skills | Background reference |
| `strategy-memory/experiences.jsonl` (untracked, 1 record) | Archive | moved | Replaced by lessons/proposals + skill versions (level C) |
| `experiments/preparation`, `experiments/records` (untracked, sqlite-utils) | Archive | moved | Records of the old experiment |
| Experiment protocols / templates | Archive (Refactor later) | moved | Protocol content to be rewritten for the new pipeline in the thesis |
| `repos/BugsInPy` submodule (staged, never committed) | Remove | `git submodule deinit` + `git rm`; `.git/modules` cleaned | Unused by anything; not part of the chosen direction |
| `repos/sqlite-utils` submodule (staged, dirty) | Remove after preserving | uncommitted fix + tests exported to `archive/.../evidence/sqlite-utils-issue-439.patch` with base revision | Out of scope of interruption safety; work preserved |
| `.gitmodules` | Remove | removed (empty) | No submodules remain |
| `repos/README.md` | Archive | `archive/.../repos-README.md` | Described removed submodules |
| `.kilo/worktrees/statuesque-frost` + branch | Remove | `git worktree remove`; branch deleted (it pointed at the same commit as `main`, clean) | Stale duplicate of the old framework |
| `.kilo/command/onboard.md`, `setup.md` | Remove | deleted | Thin wrappers around archived skills |
| `.kilo/agent-manager.json` | Keep (tool state) | untouched; `.kilo/` git-ignored | Kilo's own UI state; its stale worktree entry is harmless |
| `kilo.json` | Refactor | now loads `AGENTS.md` + `docs/architecture.md` | Old paths no longer exist |
| Kilo worktree pool (`~/.local/share/kilo/.../glory-cardboard`) | Keep | untouched | Outside the repository; owned by Kilo |
| `research/` | Keep + extend | added `2026-12-direction-validation.md` | Research notes |
| `README.md` | Refactor | rewritten | Described old structure |
| Mutation implementation (old: documentation only) | Refactor | new `src/asr/mutation/` with 6 working operators | Mutation testing is core |
| Docker probe, repro scripts (session scratchpad) | Refactor | logic moved into `execution/` and `mutation/` | Scripts were throwaway |
