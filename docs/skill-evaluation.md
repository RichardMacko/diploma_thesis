# The learning cycle: records, review, experience and skill changes

This document covers what happens between experiments (adaptivity level C) and how it feeds back
into later runs.

There are three layers. Each has its own place on disk and its own gate:

| Layer | Where | Who puts something there |
|---|---|---|
| 1. **Records** of what each run showed | `knowledge/lessons/*.md` | automatically, after every development run |
| 2. **Experience** the agent reads at the start of every run | `knowledge/experience.md` (one file) | **you**, in `asr review` (or by editing the file) |
| 3. **Skills** | `skills/` | **you**, after proposal → assessment → decision → apply |

```
run ──> report + records (automatic)                    knowledge/lessons/
              │   "N lessons wait for your review"
              v
        asr review  (or the Review page of the web UI)
              │   per finding: NEW / ALREADY KNOWN / CONTRADICTS
              │   you: add | edit text and add | reject | later
              v
        knowledge/experience.md  ──> read by every later run (guidance, not rules)
              │   entries seen in several runs are pointed out as "worth a skill change?"
              v
        asr skills propose -> assess -> decide -> apply       (P3, section 3)
```

## 1. Records (layer 1)

At the end of every run on a development task, the framework records lessons automatically. Runs of
held-out tasks, replays and runs that failed with an error are never recorded. Each record is one
finding of one run, routed to the skill used in the stage responsible for it. There are four sources:

- **Problems:** findings of the diagnosis, graded by the hidden evaluation (for example "the agent's
  test also fails on the reference fix", "repair attempts proposed no edit").
- **Strategy results:** what the chosen test strategy achieved on this kind of bug (valid test,
  invalid test, missed the bug, …).
- **Skill corrections:** where the agent had to correct or work around a skill. The agent reports
  this itself in the field `skill_feedback` of its strategy and repair answers. For runs from before
  that field existed, the sentences of the strategy rationale about adapting the template are used.
- **Reflection:** the three sources above only catch what a fixed rule anticipates. At the end of a run,
  one more model call reads the whole run and writes 0-4 lessons: what to avoid, what to try first,
  what to check early, where a skill did not fit, and what cost effort without effect
  (`asr.skills.reflection`). The model gets the run as numbered facts (F1, F2, ...). These cover the bug
  report, analysis, strategy rationale, test attempts, repair attempts, mutation loop, review and
  effort. From the hidden evaluation it gets only the verdicts and mutant outcomes; it never sees the
  reference fix. Every lesson must cite the facts it rests on. If a later fact of the run contradicts
  an earlier belief, the lesson must follow the later fact.
  The model does not set the confidence. A reflection lesson is `observed` only when it cites
  existing facts and the model marks it as shown by them. A "try first" lesson must also have held up
  in the hidden evaluation. Otherwise the lesson is a `hypothesis`, and a reflection lesson is never
  `confirmed`. Lessons about the tooling (`framework`) appear in the report as notes for the developer
  and are never offered for the experience.
  The facts are kept in `<run>/reflection.json` and the call in `llm/`. `asr run --no-reflect` skips
  the step. For an earlier run, `asr reflect <run>` does the same afterwards (the call goes to
  `<run>/reflection-llm/`) and records the lessons again.

Every record has a **confidence**:

- `confirmed`: the hidden evaluation of the run establishes it;
- `observed`: a fact in the run's records whose cause is not established. A skill correction is
  `observed` when what the agent built that way held up in the hidden evaluation;
- `hypothesis`: an inferred cause, or the agent's own claim that nothing confirmed;
- `refuted`: the hidden evaluation contradicts it (kept as a record, never offered).

An upstream-fix mutant that the agent's test misses is a `confirmed` weakness only when the reference
tests kill it. When the reference tests miss it too, it may probe behaviour outside the reported bug,
so the lesson is a `hypothesis`.

In `asr review` a reflection lesson is labelled *model reflection*, with the cited facts as evidence.
When its wording overlaps an existing experience entry, it is shown as "similar to E…", so you can
check whether it adds anything.

When the lesson rules change (`LESSON_RULES_VERSION`), `asr review` re-records every earlier run with
the new rules, so a correction reaches old runs without anyone re-extracting them by hand.

## 2. Review and experience (layer 2)

### `asr review`

`asr review` collects the records of all runs since your last review and groups them: the same
finding from several runs is **one** candidate with several runs as evidence. For each candidate it
shows, in plain words:

- what was found, which skill it concerns, and how certain it is;
- in which runs it was seen, with the evidence from the new runs;
- the text that would go into the experience (what the agent will read);
- how it relates to the experience:
  - **NEW**: nothing like it in the experience yet;
  - **ALREADY KNOWN**: the experience has this entry; adding only appends the new runs as evidence;
  - **CONTRADICTS**: a strategy result opposite to an entry for the same kind of bug.

You answer per candidate: *add*, *edit the text and add*, *reject*, or *later*. Non-interactive forms:
`asr review --list`, `asr review add <id> [--text "..."]`, `asr review reject <id> [--note "..."]`.
The web UI has the same on its **Review** page.

Decisions are kept in `knowledge/review.json` per finding and run. A rejected finding comes back only
when a *new* run shows it again.

### The experience file

`knowledge/experience.md` is one human-readable Markdown file. You may read and edit it by hand. Each
entry is a heading, the text the agent reads, and a short list of details:

```
## E1: The agent had to adapt the template of strategy `pre-cancelled-scope`

For a bug that occurs while a resource is being closed, cancel the scope as the last statement
inside the block, after the work whose effect must survive, not before the operation.

- kind: lesson
- stage: strategy, test-generation
- skill: deterministic-interruption-injection
- confidence: observed
- frameworks: anyio, asyncio, trio
- trigger: cancellation
- timing: during-cleanup
- seen in: e2-a995cdf-exp-1 (anyio-a995cdf), e2-a995cdf-off-1 (anyio-a995cdf)
- key: deterministic-interruption-injection/skill-feedback:template:pre-cancelled-scope
- added: 2026-12-07
```

Keep the text general: no file names, project names or details of a reference fix. The review flags
text that looks project-specific, and the agent's own wording of a skill correction always carries a
hint to generalise it.

### Use in a run

The run option is `--experience latest|off|X-…`; the default `latest` is the current file. The web form
offers `latest` and `off`.

- **Reproducibility.** A run records the version of the experience it read (`X-` + a hash of the file's
  content), keeps a copy as `experience.md` in its run directory, and stores the version under
  `knowledge/experience/versions/` so it can be pinned later (`--experience X-…`). Replays use the
  original run's version. Runs from before this format recorded `E-…` JSON snapshots; those ids still
  resolve.
- **Prompt guidance: the model decides what fits.** Every stage that selects skills gets, in an
  `<experience>` block after the skills, every approved entry for that stage. Each entry is shown with
  its id, title, confidence and number of runs. Which entries fit the current bug is decided by the
  model, not by the framework:
  - The block says that the entries are evidence, not rules, and that the model should apply those
    that fit this bug and ignore the others. Hypotheses are worded as "Check whether this applies
    (unconfirmed): ...".
  - The model reports its decision in `experience_used` (id and what it did because of it) and
    `experience_ignored` (id and why it does not fit). The framework records this per model call in
    `run.json` -> `experience.model_use`, including entries it did not mention. This is the model's
    claim; the reflection and the hidden evaluation show whether a used entry helped.
  - The framework keeps only the rules that make the experiment valid: the stage, never evidence from
    the current task, only approved entries. Feature similarity (confidence + runs + framework,
    trigger, timing, resource) only orders the list. If the entries of one stage exceed 24,000
    characters, the least similar ones are left out and recorded in `experience.omitted`.
  - Until 2026-12-08 the framework chose at most 4 entries by feature similarity. That ranking could
    not tell apart entries about different kinds of bug, and ties were broken by the id as text
    ("E11" before "E5"). As a result the most relevant entry (E9) was never shown in the e4 runs.
    Runs before that date used this older selection.
- **Strategy prior.** Approved strategy results shift a strategy's rule score by at most ±2, weighted
  by how similar the earlier bug was. The shortlist always keeps the best candidate by the rules alone
  plus at least one alternative, and the model makes the final choice.
- **No self-leakage.** Entries and strategy results that come only from the current task are skipped.
- **Traceability.** `run.json` → `experience.used` lists every entry that was shown (stage, confidence,
  relevance and why) and every strategy adjustment; `experience.model_use` what the model says it used
  or ignored. The report has an "Experience used" section and,
  at the end, "What this run can teach", which lists what waits for your review.

Skills never change through experience. A skill changes only through the path in section 3.
`asr review` ends with a list of experience entries that have evidence from several runs, with the
`asr skills propose` command for each: a pointer, never an automatic change.

## 3. Evaluating a skill change (P3)

### Protocol

1. **Propose.** Run `asr skills propose --lesson ...`. Lessons whose confidence is `hypothesis` are refused unless `--allow-hypotheses` is given, which is a deliberate curator decision. The proposal stores `SKILL.md.new`.
2. **Plan.** Run `asr skills assess <proposal> [--task T ...] [--repeats 2] [--experience off]`. This writes `knowledge/proposals/<P>/assessments/<A>/plan.json` and costs nothing. The plan has the following properties:
   - **Development tasks only.** The default is every ready development task with an oracle. Held-out and exploratory tasks are refused.
   - **Two arms.** The baseline pins the current version (`from_version`); the candidate pins `proposal:<P>`. The registry loads the proposal's SKILL.md without applying it.
   - **Identical conditions.** Both arms use the same provider, model, run configuration and experience. The default is `off`, so lessons cannot confound the skill effect. With `--experience latest` the plan pins the current version (`X-…`) for both arms, so a review during the assessment cannot change one arm's input.
   - **Interleaved runs.** The order alternates between baseline-first and candidate-first, so drift affects both arms alike.
   - **Warnings and estimate.** The plan warns when the framework has uncommitted changes, and estimates the model cost from earlier runs.
3. **Run.** `asr skills assess-run <A> --yes` runs ordinary experiments, tagged with `config.assessment` and `config.arm`. These are real, paid runs, and they can be resumed.
4. **Summarise.** `asr skills assess-report <A>` computes the metrics per run, arm and task:
   - `reproduced`: the agent's test fails on the buggy snapshot;
   - `test_valid`: hidden evaluation `detects-bug`;
   - `test_invalid`: the test fails on the reference fix;
   - `repair_validated` and `repair_correct` (hidden tests pass on the agent's repair);
   - `regression_clean`;
   - `mutation_score`: the agent test against mutants of the upstream fix. It is n/a when the test fails on the fix;
   - time, cost and model calls.

   A run whose oracle is invalid contributes nothing to the oracle-based metrics.
5. **Verdict.** The verdict is a recommendation:
   - `invalid-conditions`: runs differ in something other than the skill version (provider, model, configuration, framework commit, experience snapshot or task revision), or an arm ran the wrong version;
   - `insufficient-evidence`: fewer than `min_runs_per_task_arm` (default 2) completed runs for some task and arm;
   - `regression`: any of these:
     - a guarded metric drops overall (tolerance `max_rate_drop`, default 0);
     - on one task, `test_valid`, `repair_correct` or `reproduced` drops by at least half;
     - cost or time grows by more than ×1.5;
   - `improved`: no regression, and at least one primary metric (`test_valid`, `repair_correct`, `mutation_score`, `test_invalid`, `reproduced`) is better by at least the minimum effect (rates +0.25, score +0.1);
   - otherwise `no-improvement`.
6. **Decide.** Run `asr skills decide <P> accept|reject --note ...`.
   - Accepting needs an `improved` verdict on development tasks, or `--override` with a written reason. Both are recorded in `decision.json`.
   - Rejecting is always possible. A rejected proposal can never be applied.
7. **Apply.** Run `asr skills apply <P>`. Only `accepted` proposals can be applied. The CHANGELOG entry names the assessment, the verdict, any override and the decision note.
   - A proposal that was never assessed can be applied only with `--unevaluated-reason "..."`, and that reason is written to the CHANGELOG.
8. **Confirm on held-out tasks (optional, reporting only).** Run `asr skills assess <P> --heldout-confirmation`.
   - This is allowed only after the decision.
   - Its summary is marked `used_for_decision: false`, and `decide` ignores it.
   - Lessons are never extracted from held-out runs.

### Why these choices

- **Conservative thresholds.** Few runs are affordable, and the model is stochastic. A false "improved" costs more than a missed improvement, which the curator can override with a recorded reason. The thresholds live in `plan.json` (`criteria`), so they can be changed per assessment and are always documented with it.
- **Per-task regression check.** It stops a gain on one task from hiding a collapse on another.
- **Cost and time are guarded.** A skill that makes the agent slower or more expensive without a measurable gain is a regression.

## Manual verification without paid runs

```
asr diagnose <run>          # diagnosis + corroboration of a recorded run
asr review --list           # what earlier runs can teach, grouped, with NEW / ALREADY KNOWN / CONTRADICTS
asr review                  # go through it and decide; or the Review page of the web UI
asr experience              # what the agent will read in the next run
asr skills assess <proposal> --task <dev-task> --repeats 2   # writes a plan only; shows the cost estimate
```

The scripted end-to-end tests run the whole cycle on a toy repository:

- `tests/test_experience.py`;
- `tests/test_assessment.py::test_end_to_end_assessment_decision_and_apply`.
