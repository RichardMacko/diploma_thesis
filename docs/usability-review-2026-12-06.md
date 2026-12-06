# Usability and storage review (2026-12-06) - deferred

Findings of the project structure and usability review done during F1. **Nothing here is
implemented yet**; the user decided to revisit these after F0 + F1 is complete (P3 items fit the
start of F2, which touches the same paths).

## Defects

1. `events.jsonl` is modified after the shadow-repository commit: `pipeline.run_experiment` logs
   "shadow repository commit <sha>" after `shadow.commit_experiment()`, so every experiment
   directory shows as modified in the shadow repo (`git status` in
   `workspace/projects/anyio/shadow`: 4 x `events.jsonl`).
2. Agent sandboxes (`workspace/projects/<p>/sandboxes/<run>/{work,baseline}`, ~4.9 MB per anyio
   run) are never removed; everything needed is already in the shadow repository.
3. Leftovers: `workspace/smoke/` (2.6 MB, manual oracle check) and the empty
   `workspace/projects/anyio/eval/`.

## Confusing naming

4. Intake task id `<project>-<buggy revision>` (e.g. `anyio-623a480`) avoids revealing the fix,
   but the buggy revision can itself be a fix commit (623a480 is anyio #1289), ids are unreadable
   and may collide. Proposal: `<project>-<NNN>` plus a title; optional reviewed slug.
5. The same bug exists as two tasks with two naming schemes (`anyio-tempdir-cleanup-cancel`,
   `anyio-623a480`).
6. "intake" names both `intake/` (versioned evidence) and `workspace/projects/<p>/intake/` (cache).
7. "workspace" names both the directory and the `asr.workspace` package.
8. "run" and "experiment" are used interchangeably (`asr run`, `run.json`, `workspace/runs/`,
   `shadow/experiments/`).
9. Two task listings: `asr tasks` (all) and `asr task list` (intake only).
10. Two ways to create a mirror: `asr prepare <task>` and `asr repo add <url>`.

## Duplication / spread

11. One task lives in four places: `tasks/<id>/`, `oracle/<id>/`, `intake/tasks/<id>/`, and the
    shadow experiments; hidden data is split over `oracle/` and `intake/tasks/`.
12. `run.json` (232 KB for demo-anyio-2) embeds execution history and LLM call details that are
    also stored in `executions/` and `llm/`; raw pytest logs (~2-3 MB per run) are committed to
    the shadow repo on every run.
13. Run pointers in a third place (`workspace/runs/*.json`) with a scanning fallback.
14. `asr lessons <run>` re-creates the same lesson ids and overwrites their status.

## Proposed target structure

```
tasks/<id>/task.toml                      agent-visible
oracle/<id>/{oracle.toml, curation.json, fix.diff, review.md}   all hidden data of a task
repos/<project>.toml, repos/surveys/      registry and survey evidence (was intake/)
knowledge/                                lessons, proposals
workspace/projects/<p>/{mirror.git, shadow/, tmp/{sandboxes,eval,verify}, cache/}
```

## Proposed CLI additions

`asr status` (what needs attention, disk usage), `asr repo show`, `asr task list` as the single
listing (`asr tasks` alias), `asr task show`, `asr skills history`, `asr clean [--sandboxes]
[--cache] [--dry-run]` (temporary data only). Terminology: "experiment" in docs and help.

## Web UI concept

Navigation by the same nouns: Home ("needs your attention"), Repositories (candidates with score
reasons, survey verdicts), Tasks (Drafts / Ready / Rejected; review page = the seven sections of
`service.review_data`, curator-only data visually separated), Experiments (existing monitor and
tabs; hidden evaluation labelled), Knowledge (lessons, proposals with diff, skill history),
Settings/Storage (usage, cleanup). Mirrors, sandboxes and oracle files are never shown as files.

## Priorities (as proposed)

| | Change | Risk |
|---|---|---|
| P1 | fix #1; remove sandboxes after a run (`--keep-sandbox`); delete #3 leftovers | low |
| P2 | task-id scheme; single task listing; terminology | low |
| P3 | storage restructure; `status`/`clean`/`repo show`/`skills history` | medium |
| P4 | slimmer `run.json`; policy for raw pytest logs in the shadow repo | medium |
