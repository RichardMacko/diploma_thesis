# Experiments

This directory defines how to run and report studies; it contains no runner. The analyst/agent host must enforce task isolation, collect raw results, and run independent evaluation.

## Tracks

- **Controlled benchmark:** a historical bug with pinned buggy revision and independent reference oracle. Follow `protocols/controlled-benchmark.md`.
- **Independent repository:** a real issue/regression with acceptance criteria fixed before the agent run. Follow `protocols/independent-repository.md`.

Do not combine these tracks in one summary without identifying their different oracle and leakage properties.

## Before a study run

1. If preparing a new user-provided repository for the study, follow [`../skills/repository-onboarding/SKILL.md`](../skills/repository-onboarding/SKILL.md) from the main thesis repository root. This registers the repository and records project/setup discovery; it does not create an environment, install dependencies, run the full test suite, or replace track-specific task and oracle preparation.
2. Review the onboarding handoff, then use [`../skills/environment-setup/SKILL.md`](../skills/environment-setup/SKILL.md) or `/setup` when a reproducible project environment and initial test baseline must be established. Record setup commands, environment details, test results, and limitations in `experiments/preparation/` for preparation work and in the attempt record for each study run. This baseline is distinct from controlled-benchmark oracle verification.
3. Refine the research question and primary outcomes in `docs/research-design.md`.
4. Record eligibility criteria, task/revision, task wording, exclusions, condition, and analysis plan before observing the run outcome.
5. Verify the buggy baseline and independent oracle in isolated checkouts. Record environment details and preserve raw logs.
6. Freeze the task package visible to the agent. Keep evaluator-only data outside it.
7. Match model/host, tools, permissions, prompt/instructions, and resource limits across conditions. Record unavoidable differences.
8. Decide repeat count or document why the run is a feasibility pilot. Preserve every attempt and report denominators.
9. Complete `templates/experiment-record.md` for each attempt. Preserve patches, generated tests, command logs, and evaluation output by stable run ID.

## Investigating adaptivity

Treat process evidence and useful outcomes as separate questions. Preserve an ordered, concise decision trace for consequential selections and updates: context evidence available before the decision, activity/plan selected or omitted, rationale and uncertainty, result observed, and the resulting update or reason to retain the plan. For memory transfer, log the exact corpus and retrieved record IDs, source/target task relationship, fit assessment, disposition, and whether the record changed a decision. Retain tool/action logs where available to check that the trace corresponds to behavior. Do not require hidden chain-of-thought.

Before outcome review, define a coding guide with examples for evidence-supported/unsupported/not-assessable selections and warranted/unwarranted/not-assessable adjustments or transfer decisions. Reviewers should judge only the information available at each point; blind them to condition and repair outcome where practical. Report event counts, proportions and denominators, missing trace coverage, and reviewer agreement. Strategy changes, retrieved memory, or a persuasive rationale alone are not positive adaptivity findings. Keep reviewer judgments, repair correctness, generated-test contribution, mutation evidence, and efficiency distinct.

The first feasibility pilot can assess whether context, decisions, results, and updates can be captured and whether the coding guide is interpretable on the observed events. Reviewer disagreement on one attempt is exploratory, not a reliability estimate. It can provide a case-level description of selection and within-task adjustment. One attempt cannot estimate general decision rates, demonstrate causal usefulness, show cross-task transfer, or establish a memory effect. The memory-disabled pilot intentionally supplies no test of memory utilization.

Later studies should target one claim at a time:

- **Context-sensitive selection:** observe decision points over a predeclared task set; where possible compare tasks that differ on a relevant context feature. Independent coding assesses whether choices follow available evidence. Task difficulty and repository differences remain possible confounders.
- **Within-task adjustment:** code how the plan responds to material test, inspection, or tool results. Repeated matched runs can characterize stochastic variation. An evidence-linked change is a process observation, not proof of improved repair.
- **Cross-task/repository transfer:** freeze a seed corpus from separate development tasks and use target tasks disjoint from its tasks and fixes. Select target tasks with explicit source-to-target relations, including relevant and poor-fit cases if the question concerns selective transfer. Compare a corpus-enabled condition with no memory under matched settings; record retrieval and actual decision use. This assesses the memory intervention and its utilization, not memory availability alone.

For usefulness, compare process indicators with independent repair/test outcomes and efficiency. A defined memory ablation can support a causal claim about that corpus under the tested conditions, but not prove that every observed strategy choice caused the outcome. Any constrained-strategy comparison needs a justified comparator and should not be treated as the definition of adaptivity.

## Candidate first experiment

Start with a **feasibility pilot**, not an efficacy claim: use the BugsInPy `youtube-dl` bug 2 task as a candidate because the upstream project documents it as a checkout example. Before exposing it to an agent, independently verify that the pinned buggy version reproduces the benchmark's target failure and the fixed version passes it in the chosen environment. The BugsInPy reproduction project provides standardized checkout/test scripts, but benchmark environments can decay or fail to install; exclude the candidate and document why if it does not reproduce cleanly. Freeze the task wording, buggy revision, baseline evidence, independent acceptance command, environment/container digest, and leakage controls. Give the agent only the buggy checkout, task description, and normal contributor-facing materials. Run one recorded memory-disabled attempt first to validate the protocol end to end; this pilot estimates feasibility, not repair effectiveness or memory impact.

Sources: [BugsInPy upstream repository and youtube-dl bug 2 checkout example](https://github.com/soarsmu/BugsInPy/tree/master/projects/youtube-dl/bugs/2); [study of BugsInPy reproduction and environment decay](https://experts.illinois.edu/en/publications/reproducing-and-improving-the-bugsinpy-dataset).

For a later memory study, construct and freeze a seed memory from separate development tasks. Then compare memory-disabled and memory-enabled conditions on a predeclared set of eligible tasks, with matched settings and repeats justified by the research plan. Prevent target-task or reference-fix information from entering the seed memory. Record exactly what entries were retrievable, retrieved, considered, and used in each run. Do not interpret an empty-memory treatment as a test of useful prior experience.

## Interpretation

Keep repair correctness, generated-test contribution, decision evidence, optional mutation evidence, and efficiency separate. Report task-level results and all attempted runs, including failures and exclusions. A single pilot cannot establish general effectiveness, strategy adaptivity, or transferability.
