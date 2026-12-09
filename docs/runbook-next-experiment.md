# Runbook: the next experiment (presenter's script)

This is a step-by-step script for running and presenting the next experiment. Every step lists the
**CLI** command and, where one exists, the same action in the **web UI**.

The cost of each step is marked:

- **[free]**: no model call;
- **[paid]**: real model calls, plus Docker sandboxes and minutes of execution.

What the audience sees, in one sentence: *the agent repairs a bug, the framework diagnoses the run and
learns lessons from it, a later run on a different bug is guided by that experience (and records
why), and a skill change is only applied after a controlled comparison and a human decision.*

---

## Part 0 - Before the audience arrives (about 15 minutes, all free)

**0.1 Start Docker Desktop.** Wait until it says "running", then check:

```
docker info
```

A run with Docker stopped fails within about 4 s, at `prepare`.

**0.2 Open two terminals in the repository and activate the environment in both:**

```
.venv\Scripts\Activate.ps1
```

**0.3 The test suite passes:**

```
python -m pytest -q
```

**0.4 Commit the framework.** Without a commit, every run records `uncommitted changes: yes`, so its
code version cannot be identified later. The flag covers `src/`, `skills/` and `tasks/`.

```
git add src tests docs AGENTS.md
git add tasks/anyio-c237c32 oracle/anyio-c237c32 intake/tasks/anyio-c237c32
git add tasks/anyio-f6a15f6-2d33ed intake/tasks/anyio-f6a15f6-2d33ed
git commit -m "P0-P3: validity gate, diagnosis, lessons, experience, skill assessment"
git status --short -- src skills tasks
```

- The last command must print nothing.
- The second `git add` line adds the approved task `anyio-c237c32`.
- The third line adds a *draft* task. A draft cannot run without approval, so it is harmless to commit.

**0.5 Decide what the agent should know.** Earlier runs' lessons are recorded automatically; only
what you approve reaches the agent. Go through them once:

```
asr review
```

For each finding it shows what was found, how certain it is, in which runs, and whether it is NEW,
ALREADY KNOWN or CONTRADICTS the experience. Answer `a` (add), `e` (edit the text, then add), `r`
(reject) or `l` (later). Then look at what the agent will read:

```
asr experience
```

Optionally, commit `knowledge/` now; this keeps exactly what the agent will be shown in the history.

**0.6 Start the web UI in the second terminal and leave it running:**

```
asr web
```

Then open http://127.0.0.1:8765.

**0.7 (Recommended) Start arm A of the experiment now** (step 4.2). A run takes 20-30 minutes, so it
is finished by the time you present it.

---

## Part 1 - The tasks (1 minute, free)

| CLI | Web |
|---|---|
| `asr tasks` | *Experiments* page, "Task" drop-down; *Intake* page, "Approved (ready to run)" |

What to say:

- **Development** tasks (`anyio-c237c32`, `anyio-d517ee1`, `anyio-tempdir-cleanup-cancel`) are used for
  learning and for tuning skills.
- The **held-out** task (`httpcore-bfe97bc`, a different library) is reserved for the final
  evaluation. Nothing is learned from it.
- Each task shows the agent only the buggy revision and a bug description. The fix and the reference
  tests are in `oracle/`, which the agent's code cannot import (`tests/test_isolation.py`).

---

## Part 2 - Where we are: the last experiment (5 minutes, free)

| CLI | Web |
|---|---|
| `asr runs` | *Experiments* table |
| `asr show 20261207T173622Z-anyio-c237c32` | click the run, then the *Outcome* and *Hidden evaluation* tabs |
| `asr diagnose 20261207T173622Z-anyio-c237c32` | *Records* tab, "Diagnosis" |

What to say: the same task, before and after the P0 fixes.

| | Run of 6 Dec (`20261206T220504Z`) | Run of 7 Dec (`20261207T173622Z`) |
|---|---|---|
| Agent's test on the reference fix | **fails on the fix** (invalid test) | passes (`detects-bug`) |
| Repair | no edits in 3 attempts | validated; the reference tests pass on it |
| Same function changed as upstream | - | yes (`connect_tcp`) |
| Mutants of the upstream fix killed | - | agent test 6/7, reference tests 3/7 |
| Diagnosis | primary cause `repair-no-edits` | no blocking finding |
| Cost / time | $0.38 / 16 min | $0.54 / 21 min |

Caveats, said honestly:

- This is one run per condition with a stochastic model, so it is not proof that the fixes caused the
  improvement.
- The run of 7 Dec ran on uncommitted code. That is why step 0.4 exists.
- The regression check shows 208 failures that were already there before the repair. All are listener,
  UDP and DNS tests in `test_sockets.py`, which fail in the Docker sandbox. None of them is a
  `connect_tcp` test, so the regression signal for this bug is intact.

---

## Part 3 - What the system learned (3 minutes, free)

| CLI | Web |
|---|---|
| `asr review --list` | *Review* page, left column |
| `asr experience` | *Review* page, right column "Experience" |
| `knowledge/experience.md` | - (open the file; it is plain Markdown) |

What to say:

- There are three layers:
  - **records**, written automatically after every run;
  - **experience**, one file the agent reads, which only receives what a person approves;
  - **skills**, changed only after a controlled comparison and a decision.
- Every lesson carries a **confidence level**:
  - *confirmed*: the hidden evaluation established it;
  - *observed*: a fact in the run's own records;
  - *hypothesis*: an inferred cause, or the agent's own claim.
- A good example from the runs of `anyio-a995cdf`: both runs corrected the same template of the skill
  `deterministic-interruption-injection` in the same way, and the hidden evaluation confirmed the
  resulting tests. In the review this is a "skill correction" seen in 2 runs.
- What is never offered: held-out runs, replays (not independent evidence), refuted lessons. And a run
  never receives experience that comes only from its own task.

---

## Part 4 - The new experiment (live)

### 4.1 The question

> Does experience from other bugs change the agent's decisions on a new bug, and is the result still
> correct?

**Task: `anyio-d517ee1`** ("Cancelled waiters can leave anyio Lock and Semaphore in an inconsistent
state"). The reasons for this task:

- It is a development task with a different kind of bug: a lock waiter, not a socket leak.
- It receives experience only from *other* tasks; what exactly depends on what you approved in step 0.5.
- In the earlier run on this task (F4, older framework), the rule scores were:
  - `timeout-expiry` 5;
  - `cancel-at-await-point` 4;
  - `pre-cancelled-scope` 4.

  The model chose `cancel-at-await-point`, and the run succeeded.
- If you approved strategy results in which `pre-cancelled-scope` produced valid tests on cancellation
  bugs, the experience raises it (by at most +2), so it probably moves to first place.

  So this experiment shows whether the model follows the prior or overrides it. Either answer is
  informative.

Two arms with identical conditions: the same commit, model, task and settings. Only the experience
setting differs. **Do not add anything in `asr review` between the two arms**, so both see the same experience.

### 4.2 Arm A: without experience, via the CLI [paid, about 30 min, about $1]

```
asr run anyio-d517ee1 --experience off --run-id e1-d517ee1-off-1
```

### 4.3 Arm B: with experience, via the web UI [paid, about 30 min, about $1]

On the *Experiments* page, under "New experiment":

1. Task: `anyio-d517ee1`.
2. Provider: Claude Code. Model: `sonnet`, the same as arm A.
3. **Experience from earlier runs: on (default)**, the current `knowledge/experience.md`.
4. Max improvement iterations: 3. Leave "hidden evaluation" ticked and the two ablations unticked.
5. Click **Start experiment**.

The page switches to the live run. Show the audience:

- the *Pipeline* list on the left, which fills stage by stage;
- the *Live event log*, with the lines `experience for 'test-generation': ...` and the strategy choice.

The CLI equivalent (`latest` is the default; a version printed in a run's report, `X-...`, can be pinned instead):

```
asr run anyio-d517ee1 --experience latest --run-id e1-d517ee1-exp-1
```

Run the two arms one after the other, not at the same time. They share the shadow repository.

### 4.4 What to show while a run is going

| Stage | Talking point |
|---|---|
| analyse | Static facts plus model analysis: trigger, timing, resource. |
| select | Skills per stage, plus at most 4 relevant lessons; strategy candidates ranked by rules, adjusted by experience by at most 2, with the best rule-based candidate always kept. |
| generate_test | The test must fail on the buggy code *for the right reason* (the validity gate: predicted exception or invariant assertion, not a teardown error). |
| repair | Validated by real execution; at most one bounded test revision if the repair stage blames the test. |
| improve | Mutation-guided refinement of the test. |
| regression, review | The project's own tests; the model's review lists what it did not verify. |
| diagnose | Deterministic, agent-side: findings are *observed* or *hypothesis*. |
| evaluate | Hidden oracle, after the agent is done: reference tests, reference fix, mutants of the fix. |

---

## Part 5 - Compare the two arms (5 minutes, free)

| CLI | Web |
|---|---|
| `asr compare --task anyio-d517ee1` | *Experiments* table, both rows |
| `asr show e1-d517ee1-off-1` and `asr show <arm B run id>`, sections "Strategy selection" and "Experience used" | run page, *Analysis & strategy* tab (columns "Rule score" and "Experience") |
| | run page, *Records* tab ("Experience used", "Diagnosis", **Show full report**) |

Fill in during the presentation:

| | Arm A (off) | Arm B (experience) |
|---|---|---|
| Strategy chosen | | |
| Did experience change the ranking or the choice? (`agent.strategy.experience`) | n/a | |
| Lessons shown to the agent (stage, confidence) | none | |
| Test valid on the reference fix (`detects-bug`) | | |
| Repair correct (reference tests pass) | | |
| Agent test vs. mutants of the upstream fix | | |
| Diagnosis, primary cause | | |
| Cost / time | | |

How to read the result:

- **Same strategy, both valid:** experience was available but did not change the decision. That is
  fine; experience is guidance, not a rule.
- **Arm B followed the prior and is still valid:** experience transferred across bugs.
- **Arm B followed the prior and the test is invalid, or misses the bug:** the prior did not transfer.
  That outcome is offered in the next `asr review` as CONTRADICTS, so the loop can correct itself.
  It is also evidence for the open question of whether the ±2 prior is too strong.
- **In every case:** one run per arm is a demonstration, not a statistical result. A claim needs
  repeats (`--run-id e1-d517ee1-off-2`, and so on) or the assessment in Part 7.

---

## Part 6 - Close the loop (3 minutes, free)

At the end of each run the terminal (and the report's last section, "What this run can teach") says
how many lessons wait for review.

Two kinds of lesson wait there:
- Rule-based lessons, from the diagnosis, the strategy result and the agent's skill feedback.
- *Model reflection* lessons. After the run, one model call reads the whole run as numbered facts and
  writes what to avoid, what to try first and what was wasted. Each lesson cites the facts it rests
  on. The framework, not the model, decides how certain the lesson is.

The report's section "Reflection" lists them with their evidence.

| CLI | Web |
|---|---|
| `asr review` | *Review* page: **Add to experience** / **Reject**, with the text editable |
| `asr experience` | *Review* page, right column |

What to say: you decide what enters the experience, and the next run on any *other* task reads it.
The next run on `anyio-d517ee1` does not see it, because its own lessons are excluded. When an entry
has evidence from several runs, `asr review` lists it under "worth a skill change?" with the
`asr skills propose` command: that is the bridge to Part 7.

---

## Part 7 - Changing a skill needs evidence and a human (5 minutes, free unless you choose to run it)

| CLI | Web |
|---|---|
| `asr skills list` | *Skills* page (version, changelog) |
| - | *Lessons* page, right column "Proposals" (`P-2026-12-06-test-evaluation-mutation-1`, status `proposed`) |
| `asr skills assess P-2026-12-06-test-evaluation-mutation-1 --repeats 2` | - (CLI only) |
| `asr skills decide P-2026-12-06-test-evaluation-mutation-1 accept --note "demo"` | - (CLI only) |

What to show:

1. **`assess`** writes a *plan* only. It covers:
   - the two arms: the current version 1.0.0 against the proposal, which is loaded without being applied;
   - the three development tasks, two repeats each, in interleaved order;
   - experience `off` for both arms;
   - a cost estimate.

   Nothing runs yet. The plan is stored in
   `knowledge/proposals/P-2026-12-06-test-evaluation-mutation-1/assessments/<A>/plan.json`.
2. **`decide ... accept`** is **refused**: there is no `improved` verdict yet. This is the human gate.
3. The paid part, not to run live (12 runs, several hours, several dollars):

   ```
   asr skills assess-run <A> --yes
   asr skills assess-report <A>
   asr skills decide P-2026-12-06-test-evaluation-mutation-1 accept|reject --note "..."
   asr skills apply P-2026-12-06-test-evaluation-mutation-1    # only after "accept"
   ```

   - The verdict is one of `improved`, `no-improvement`, `regression`, `insufficient-evidence` or
     `invalid-conditions`.
   - A rejected proposal can never be applied.
   - An honest expectation: this proposal changes the *improvement* stage, and mutation scores on the
     development tasks are already high. `no-improvement` is likely, and a correct rejection is also a
     result.

---

## What not to do (also good answers to audience questions)

- **Do not run or learn from the held-out task while developing.**
  - `httpcore-bfe97bc` was already run twice during intake development (F4). Disclose this in the
    thesis, or add a fresh held-out task before the final evaluation.
  - `asr lessons` refuses held-out runs.
- **Do not apply a proposal** without `assess` → `decide`. The only exception is
  `--unevaluated-reason`, whose reason is written into the CHANGELOG.
- **Do not change** `skills/` or `knowledge/experience/` between the arms of one comparison. Both are
  experiment inputs, and runs record their versions.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Run errors in seconds at `prepare`: "failed to connect to the docker API" | Docker Desktop is not running (step 0.1). |
| Web run shows `aborted` | The run process died (for example, the terminal was closed). `asr show <run>` shows how far it got. |
| `asr show` header says "uncommitted changes: yes" | Commit `src/`, `skills/` and `tasks/` before the next run (step 0.4). |
| Arm B's report says "Experience used: none" | The experience is empty or nothing in it was relevant. Check with `asr experience`. |

## Cheat sheet

| Goal | CLI | Web | Cost |
|---|---|---|---|
| List tasks | `asr tasks` | Experiments, Task drop-down | free |
| List runs | `asr runs` | Experiments table | free |
| Run an experiment | `asr run <task> [--experience off\|latest\|X-...] [--run-id ID] [--no-reflect]` | Experiments, New experiment | paid |
| Read a run | `asr show <run>` | click the run | free |
| Diagnose a run | `asr diagnose <run>` | run page, Records tab | free |
| Compare runs of a task | `asr compare --task <task>` | Experiments table | free |
| Review what runs can teach | `asr review` (`--list`, `add <id>`, `reject <id>`) | Review page | free |
| Show the experience | `asr experience` (or open `knowledge/experience.md`) | Review page | free |
| Raw records of one run | `asr lessons <run>` | - | free |
| Model reflection on an earlier run | `asr reflect <run> [--force]` | - | paid (one call) |
| Skills and versions | `asr skills list` | Skills page | free |
| Propose a skill change | `asr skills propose --lesson ...` | - | free |
| Plan an assessment | `asr skills assess <P> [--task T] [--repeats 2]` | - | free |
| Run an assessment | `asr skills assess-run <A> --yes` | - | paid |
| Assessment verdict | `asr skills assess-report <A>` | - | free |
| Human decision | `asr skills decide <P> accept\|reject --note ...` | - | free |
| Apply a skill change | `asr skills apply <P>` | - | free |
| Web UI | `asr web` (http://127.0.0.1:8765) | | free |
| Whole repository, no task (interactive; stops at every proven bug with a fix diff to accept, then goes on) | `asr run <project> [--rev R] [--experience off\|latest] [--battery off\|latest] [--model opus]` | - | paid |
| Test-pattern battery | open `knowledge/battery.md`; record in `knowledge/battery-record.json` | - | free |

### `asr run <project>`: a whole repository instead of a task
The same `asr run`: with a task id it runs the task pipeline, with a registered repository
(`asr repo add`) it runs the skill `repository-interruption-test-suite`. It creates a sandbox of the
revision (no history), builds the test environment and opens Claude Code in your terminal with the
skill, the test-pattern battery, the experience and a short brief. The model picks the battery
patterns that fit each component, builds concrete tests from them (`tests/**`) and runs tests only
through `asr run-tests` (Docker, no network; with `--fix` on a throw-away copy with its proposed
files). When a test proves a bug, it stops and proposes the fix as an edit: you see old and new code
as a diff and accept or decline it; then it goes on. When you close the session the run is recorded
like every other run (`asr runs`, `asr show <run>`, web): a framework summary on top of the model's
`report.md` (duration, cost, findings, decisions), `new-tests.diff`, `accepted-fixes.diff`,
`decisions.md`, `results.json`, `run.json` (skill, battery and experience versions, environment).
A historical revision: `asr run anyio --rev <buggy-commit>`.

Three kinds of knowledge, three speeds:
- **skill** (how to work): changed rarely, with evidence (`asr skills propose` -> `assess` -> `decide`);
- **battery** `knowledge/battery.md` (general test patterns with a test skeleton): the model proposes
  new or better patterns at the end of a run, you add them with `asr review`; the framework keeps
  each pattern's record (used / found a real bug / false alarm) in `knowledge/battery-record.json`;
- **experience** `knowledge/experience.md` (lessons): `asr review` as before.

Concrete tests of one run (`new-tests.diff`) are a result, not knowledge: they call one project's API.
Nothing is learned from a run on a held-out revision.
