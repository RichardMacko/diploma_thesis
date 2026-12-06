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
| [anyio/f4-anyio-d517ee1-1](anyio/f4-anyio-d517ee1-1/report.md) | `anyio-d517ee1` (intake, F4) | `9477202` | agent-completed (29 min, $0.98). The test reproduces the bug and the first repair is validated. An accepted improvement raises the agent's mutation score to 1.0 (16/16). Regression is clean (235 tests) and the hidden tests pass on the repair. On mutants of the historical fix the agent test kills 12/14 and the hidden tests 0/14. |
| [httpcore/f4-httpcore-bfe97bc-2](httpcore/f4-httpcore-bfe97bc-2/report.md) | `httpcore-bfe97bc` (intake, F4) | `ae03963` | agent-incomplete (3 min, $0.26). The test reproduces the bug, but 2 of its 6 cases also fail on the upstream fix (`fails-on-fixed`, over-specified). No repair passed it; the oracle is valid. |
| [httpcore/f4-httpcore-bfe97bc-1](httpcore/f4-httpcore-bfe97bc-1/report.md) | `httpcore-bfe97bc` (intake, F4) | `2646bb5` | error: framework defect. A repair answer with an edit lacking `file` crashed the run (`KeyError`). Fixed in F4; kept as evidence. |

`demo-anyio-2` was replayed after F0 + F1 (`f1-compat-replay-demo-anyio-2`, shadow commit
`2931e69`) with identical outcome, evaluation, image, skills, patches and final test.
| [anyio/f6-anyio-f6a15f6-713c98-1](anyio/f6-anyio-f6a15f6-713c98-1/report.md) | `anyio-f6a15f6-713c98` (exploratory, F6; no oracle) | `8ca1a2a` | agent-completed (5 min, $0.35). Finding **confirmed**: the agent test shows that `StapledByteStream/StapledObjectStream.aclose()` leaves the receive stream open when closing the send stream is cancelled or raises. Repair (`try/finally`) validated and kept as a patch. Mutation score 1.0 (6/6) and regression is clean. The hidden evaluation was skipped because there is no oracle. This is a plausible defect that has not been reported upstream. |
