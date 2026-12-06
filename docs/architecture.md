# Architecture

## Overview

```
                    framework repository (this repo)                         workspace/ (git-ignored)
 +---------------------------------------------------------------+   +-------------------------------------------+
 | tasks/<id>/task.toml   agent-visible bug report + environment |   | projects/<p>/mirror.git   bare upstream    |
 | oracle/<id>/oracle.toml  hidden: fix revision, hidden tests   |   | projects/<p>/sandboxes/<run>/work|baseline |
 | skills/<name>/          versioned domain skills (+ data)      |   | projects/<p>/shadow/      SHADOW GIT REPO  |
 | knowledge/              lessons + skill proposals             |   |     experiments/<run-id>/  all artifacts   |
 | src/asr/                engine (CLI + web UI on top)          |   | projects/<p>/eval/        oracle scratch   |
 +---------------------------------------------------------------+   | runs/<run-id>.json        run index        |
                                                                     +-------------------------------------------+
```

The engine is a Python package (`src/asr`) with no runtime dependencies beyond the standard
library. The CLI (`asr`) and the web UI (`asr web`) are thin layers over the same engine; the
UI starts runs as `python -m asr run` subprocesses and reads the files they write.

### Package map

| Module | Responsibility |
|---|---|
| `config` | Agent-visible `Task` (bug report, revision, environment) and `RunConfig` |
| `workspace.mirror` | Bare mirror of the upstream repository (read-only input) |
| `workspace.sandbox` | History-free snapshot of one revision for the agent (`git archive` + fresh one-commit repo) |
| `workspace.shadow` | Per-project shadow Git repository for experiment artifacts |
| `execution` | `DockerExecutor` (content-addressed image per environment spec, `--network none`), `LocalExecutor`, `PytestRunner` (JUnit XML -> classified outcomes, stability reruns) |
| `skills.registry` | Load `SKILL.md` frontmatter, select skills per stage with recorded reasons, pin versions, disable for ablations |
| `skills.evolution` | Lessons -> proposals -> apply (version bump, CHANGELOG, history snapshot); cross-version comparison |
| `llm` | Provider abstraction: Claude Code headless (default), Claude API (official SDK, optional), replay, scripted (tests); `Transcript` stores every call |
| `agent.*` | The agent stages (below). Never imports `evaluation` (enforced by `tests/test_isolation.py`) |
| `mutation` | Operator registry (one class per operator), scope (functions changed), engine (apply -> run -> restore -> classify) |
| `evaluation` | Hidden oracle: loads `oracle/`, evaluates after the agent phase |
| `pipeline` | Orchestrates one run and writes `run.json`, `evaluation.json`, `report.md`, `events.jsonl` |
| `web` | Standard-library HTTP server + static single-page app |

## Task intake (before the pipeline)

`asr.intake` turns a repository into reviewed tasks (historical mode: mined fix commits whose
tests are transplanted onto the parent to derive and verify the oracle; exploratory mode:
planned). It is curator-side like `asr.evaluation`: it reads fixes and writes `oracle/` and the
versioned curation records in `intake/`; agent-side modules never import it. CLI and (later) the
web UI share `asr.intake.service`. Details: `docs/intake.md`.

## The run pipeline

| Stage | What happens | Adaptivity |
|---|---|---|
| prepare | mirror, sandbox (+ untouched baseline copy), Docker image, provider, skill manifest | - |
| analyze | static scan (framework imports, test infrastructure, identifiers in the report -> definitions, per-function await/shield/finally facts), then model analysis (trigger, timing, resource, consequences, invariants, suspected locations) | A: skills selected from repository/bug features |
| select | rule-based ranking of the strategy catalogue (`deterministic-interruption-injection/strategies.toml`), model chooses with rationale and rejected alternatives | A |
| generate_test | model writes a test file; executed N times on the buggy sandbox; rejected if it passes, is flaky, cannot be collected, or fails because of its own error; feedback loop | B (execution feedback) |
| repair | model returns search/replace edits (library code only); the test must pass N times; retry with feedback | B |
| improve | mutants of the repaired code (functions changed by the repair + suspected functions) -> survivors -> model classifies each survivor (test gap / equivalent / out of scope) and proposes a refined test -> re-validated (buggy fails, repaired passes, no killed mutant lost, at least one new kill) -> accepted or rejected with reasons | B |
| regression | related existing tests on baseline vs repaired; regressions confirmed by rerun; pre-existing failures reported separately | - |
| review | model reviews patch + evidence; lists unverified aspects | - |
| evaluate | **hidden**: agent test on upstream buggy/fixed; mutants of the upstream fix (agent test vs reference tests); reference tests on agent repair; oracle sanity; patch comparison | - |
| records | `run.json`, `report.md`, shadow commit | C: lessons are extracted later |

Signals are kept separate throughout: bug detection, stability (flakiness), mutation kill,
invalid mutant (collection error), claimed equivalence (recorded as a claim, never as a kill),
regression vs pre-existing failure.

### Why the improvement loop runs on the agent's repair (blind mode)

The intuitive order "test -> fixed revision -> mutate the fix -> improve test -> repair" needs the
fixed code before the repair exists. Giving the agent the historical fix would leak the answer.
In blind mode the agent's own validated repair is the "fixed" version for agent-side checks;
the historical fix is used only by the hidden evaluator, which also mutates the *upstream* fix so
that test strength is measured against ground truth. A future "test-generation only" experiment
mode (fix given, no repair) fits the same pipeline by skipping the repair stage.

## Adaptivity levels

- **A - during execution:** per-stage skill selection from repository/bug features
  (`applies_when`), rule-based + model strategy choice; all choices and rejected alternatives are
  recorded in `run.json` (`skill_selection`, `agent.strategy`).
- **B - during problem solving:** execution feedback loops for test generation and repair, and the
  mutation-guided improvement loop with explicit acceptance criteria and a history of every
  iteration (`agent.improvement.history`).
- **C - between experiments:** `asr lessons <run>` turns evidence (hidden-test failures, surviving
  upstream mutants, rejected refinements, accepted refinements) into lesson files; `asr skills
  propose` drafts a revision; `asr skills apply` bumps the version, snapshots the old version under
  `history/`, and appends a CHANGELOG entry linking proposal, lessons and runs. Runs record skill
  versions + hashes; `asr compare` groups runs by skill-version set; `--skill name=version` re-runs
  with an old version. Lessons are refused for `split = "heldout"` tasks.

## Research Workspace + Shadow Repository

**Principles:** upstream never modified; framework repository never contains target code; every
artifact traceable to (upstream revision, framework commit, skill versions + hashes, model).

### Mirror + archived sandbox vs. worktree vs. submodule

| Option | Pros | Cons | Decision |
|---|---|---|---|
| Git **submodule** of the target in the framework repo | pins a commit in the framework history | framework history polluted by target bumps; one checkout per repo (parallel runs collide); full history including the *future fix* is inside the working tree; easy to commit target changes by accident (exactly what happened with sqlite-utils) | rejected (removed) |
| **Worktree** of a full clone per run | cheap, fast | the worktree shares the object database: `git log --all` / `git show <fix>` reveal the fix to a tool-using agent | rejected for agent sandboxes |
| **Bare mirror + `git archive` snapshot** in a fresh one-commit repo | upstream objects stay outside the sandbox; agent sees exactly one revision; diffs against tag `base`; parallel runs independent; mirror reused offline | snapshot costs a full extraction (~1 s for anyio); no upstream history for legitimate archaeology (`git blame`) | **chosen** |
| Shadow repository per project | artifacts versioned independently of the framework; one commit per experiment; can be pushed to a private remote | another repo to manage | **chosen** for results |

The baseline copy (`sandboxes/<run>/baseline`) is the untouched snapshot used for regression
baselines and for re-checking refined tests against buggy code.

## Separation of concerns

| Concern | Location | Who reads it |
|---|---|---|
| Agent-facing content | `tasks/*/task.toml` (agent view), `skills/`, sandbox | agent stages |
| Runner | `asr.execution` | pipeline, evaluator |
| Hidden oracle | `oracle/*/oracle.toml` | `asr.evaluation` only, after the agent phase |
| Result storage | shadow repo `experiments/<run-id>/` | CLI, UI, lessons |

The model never runs tools: every prompt is assembled by the framework from the agent view, the
sandbox and skill text (`claude -p --tools "" --setting-sources ""`). Static tests assert that no
agent-side module imports `asr.evaluation` and that the task's agent view contains no fix data.

**Baselines and ablations** use the same pipeline: `--disable-stage improve`, `--disable-stage
strategy`, `--disable-skill <name>`, `--skill name=version`, `--provider/--model`. A "standard agent"
baseline (e.g. Claude Code with tools in the sandbox, no skills) can be added as another stage
implementation operating on the same sandbox and evaluated by the same oracle.

## Records

`experiments/<run-id>/`:
`run.json` (task view, upstream revision, framework commit + dirty flag, provider/models, LLM
totals and per-call cost, skill manifest + per-stage selection, strategy decision, every stage's
status and timing, analysis, test attempts, repair attempts with patches, improvement history,
mutant results, regression comparison, review, executions index), `evaluation.json`,
`report.md`, `events.jsonl`, `analysis/`, `tests/` (every test version), `patches/`,
`mutation/`, `llm/NNN-purpose.json` (prompt + response, redacted), `executions/NNN-label/`
(JUnit XML, output, command), `evaluation/executions/`.

Secrets: values of environment variables whose names look like credentials and well-known token
shapes are redacted from every file the framework writes; the local executor strips such
variables from the environment of the code under test; Docker runs get only the task's env.

## Superpowers (obra/superpowers)

Reviewed (commit 22f0b46). Superpowers is a developer-workflow skill library (TDD,
systematic debugging, verification-before-completion, planning, code review, git worktrees) that
auto-triggers mandatory workflows in an interactive coding agent. It does not overlap with the
domain skills here (interruption-safety analysis, injection, invariants, mutation, repair
patterns). Decision: **not installed into the framework**; recommended only for *developer*
sessions working on this repository. It cannot interfere with experiments because model calls
use `--setting-sources ""` (no user/project plugins or skills). Two ideas were adopted in our own
terms: verification before claiming success (every claim in a report is backed by an execution)
and explicit rejection reasons for every iteration.
