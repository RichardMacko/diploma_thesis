# Versioned experiment evidence

Durable copies of selected experiments, so that key results survive independently of the
git-ignored `workspace/`. The complete record of every experiment, including raw pytest logs,
stays in the project's shadow repository (`workspace/projects/<project>/shadow/experiments/<run>`).

**Curator-side data.** `evaluation.json` and `evaluation/` contain the hidden evaluation (fix
revision, hidden tests). Like `oracle/`, this directory is never read by the agent-side code.

## What is copied

From each experiment directory: `run.json` (metadata, configuration, stage results), `report.md`,
`evaluation.json` and `evaluation/executions/*/result.json`, `events.jsonl`, `analysis/`, `llm/`
(model calls), `mutation/`, `patches/` (repair diffs), `tests/` (generated tests), and
`executions/*/result.json` (per-execution test results).

Not copied: raw `junit.xml` and `output.txt` logs (about 2.3 MB per run).

Absolute local paths are rewritten to `<workspace>/...` and `<root>/...` placeholders. No other
content is changed.

## Index

| Experiment | Task | Shadow commit | Outcome |
|---|---|---|---|
| [anyio/demo-anyio-2](anyio/demo-anyio-2/report.md) | `anyio-tempdir-cleanup-cancel` | `146d61d` | The agent test reproduces the bug and kills all 5 mutants (score 1.0). The repair is validated, the hidden tests pass on it, and regression is clean. |

`demo-anyio-2` was replayed after F0 + F1 (`f1-compat-replay-demo-anyio-2`, shadow commit
`2931e69`) with identical outcome, evaluation, image, skills, patches and final test.
