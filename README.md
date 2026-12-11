# ASR - Adaptive AI-driven testing and repair of interruption-safety bugs

Diploma thesis framework: *AI-Driven Automated Software Repair: Adaptive Processes for Test and
Repair Generation* (SK: *Automatizovaná oprava softvéru riadená umelou inteligenciou: adaptívne
procesy na generovanie testov a opráv*).

**Thesis text:** [docs/diplomova-praca.pdf](docs/diplomova-praca.pdf) (Slovak; current version for Project Seminar 2) · presentation: [SK](docs/projektovy-seminar-2.pptx), [EN](docs/projektovy-seminar-2-en.pptx) · project website: <https://www.st.fmph.uniba.sk/~macko77/>

Focus: **interruption-safety bugs in Python asynchronous libraries** - code that misbehaves when
an operation is interrupted by cancellation, a timeout, an exception or an early close (leaked
resources, inconsistent state, swallowed cancellation, masked errors, hangs).

For a real bug the framework analyses the repository and the report, selects skills and a test
strategy, generates a test and proves it fails on the buggy snapshot, repairs the code, mutates
the repair with domain operators to find weaknesses in the test, refines the test, validates
against the existing suite, and finally compares everything with the historical fix in a hidden
evaluation. Every step is a real execution in Docker; every decision is recorded.

## Quick start

Prerequisites: Python >= 3.12, Git, Docker, and Claude Code (logged in) for the default model provider.

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"          # Linux/macOS: .venv/bin/pip
.venv/Scripts/python -m pytest                 # framework self-tests (~1 min)

asr tasks                                      # list tasks
asr prepare anyio-tempdir-cleanup-cancel       # mirror upstream + build the Docker test image
asr run anyio-tempdir-cleanup-cancel           # full experiment (Claude Code, Sonnet), ~10 min
asr runs                                       # list experiments
asr show <run-id>                              # Markdown report
asr web                                        # UI at http://127.0.0.1:8765
```

Preparing new tasks from a repository's history (intake, see `docs/intake.md`):

```bash
asr repo add <github-url>                          # register: mirror + detected environment
asr repo env <project> --rev <sha>                 # environment detected for a revision
asr repo candidates <project>                      # ranked candidate fix commits
asr task create <project> --commit <sha>           # verify the oracle, describe the bug (issue/changelog/model), draft
asr task review <task-id>                          # interactive review and approval
asr repo scan <project>                            # exploratory: static scan for suspected problems
asr task from-finding <project> <finding-id>       # exploratory draft (no oracle; outcome confirmed/unconfirmed)
```

The same workflow is available in the web UI (`asr web` -> Intake): repository registration,
candidate mining, exploratory scans, draft creation, review and approval.

Other commands: `asr run --replay <run-id>` (re-execute with recorded model responses),
`asr run --disable-stage improve|strategy`, `--disable-skill <name>`, `--skill name=version`,
`--provider anthropic --model claude-opus-5-5` (needs `pip install -e .[anthropic]` and
`ant auth login` or `ANTHROPIC_API_KEY`), `asr lessons <run-id>`, `asr skills list|propose|apply`,
`asr compare`, `asr mutants <file.py>`.

## Repository layout

| Path | Content |
|---|---|
| `src/asr/` | engine (agent stages, execution, mutation, skills, LLM providers, evaluation, CLI, web UI) |
| `skills/` | 7 versioned domain skills (+ CHANGELOG and machine-readable catalogues) |
| `tasks/` | agent-visible task definitions |
| `oracle/` | hidden ground truth (fix revision, reference tests) - read only by `asr.evaluation` |
| `intake/` | task-intake evidence: repository registry, surveys, exploratory scans, curation records (curator-side) |
| `knowledge/` | lessons and skill proposals (between-experiment adaptation) |
| `results/` | versioned copies of key experiment evidence (curator-side; see `results/README.md`) |
| `tests/` | framework tests (operators, parsing, skills, workspace isolation, oracle isolation, end-to-end) |
| `docs/` | architecture, demo, cleanup report, roadmap |
| `research/` | research notes (direction validation, verified task pool) |
| `archive/` | the previous methodology prototype (kept for provenance) |
| `workspace/` | runtime only, git-ignored: upstream mirrors, sandboxes, per-project shadow repositories |

See [docs/architecture.md](docs/architecture.md) and [docs/demo.md](docs/demo.md).
