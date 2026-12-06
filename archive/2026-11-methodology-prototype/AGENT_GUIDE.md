# Agent Guide

Use this guide from the target repository. It is a compact entry point; load only the relevant workflow and skills for the task.

## Operating principles

1. Read target-repository instructions and inspect status, revision, layout, dependencies, tests, and task constraints before acting.
2. Distinguish observed facts, interpretations, and unknowns. Use exact commands and results as evidence.
3. Choose a path based on the repository and defect evidence. Activities may be skipped, repeated, reordered, or stopped; explain consequential choices briefly. Do not follow every skill by default or invent numeric gates without evidence.
4. Inspect Strategy Memory when relevant. Treat prior records as contextual evidence, check their fit, and record reuse, adaptation, or rejection.
5. Prefer the repository's tools and established libraries. Do not add framework code or dependencies without a demonstrated need.
6. Keep diagnosis, generated tests, and repair changes distinguishable when that helps evaluation. Respect the user's authorization and the experiment's information boundary.
7. Validate claims with observed results. Label checks as passed, failed, blocked, or not run; separate pre-existing failures from introduced failures.
8. Record meaningful attempts, including failures and inconclusive results. Do not claim learning until an experience is saved and later considered.

## Controlled-task boundary

For benchmark tasks, use only the agent-visible task package. Do not inspect or expose reference fixes, hidden tests, solution notes, fix commits, or metadata that gives away the answer. Keep evaluation artifacts outside the agent-visible checkout. If leakage occurs or cannot be ruled out, report it and do not describe the run as independent diagnosis.

## Entry points

- Read [`workflows/adaptive-repair.md`](workflows/adaptive-repair.md) to plan the work.
- Load relevant procedures from `skills/` only as needed.
- When the user provides a Git repository to prepare for an experiment, work from the main thesis repository root and follow [`skills/repository-onboarding/SKILL.md`](skills/repository-onboarding/SKILL.md). Use [`skills/repository-analysis/SKILL.md`](skills/repository-analysis/SKILL.md) later for task-focused analysis of the prepared checkout.
- After reviewing onboarding discovery, use [`skills/environment-setup/SKILL.md`](skills/environment-setup/SKILL.md) (or `/setup`) when a project environment and initial test baseline need to be established. Onboarding does not install dependencies or run the baseline suite.
- For a study run, follow `experiments/protocols/` and complete `experiments/templates/experiment-record.md`.
- For memory use, follow `skills/strategy-memory/SKILL.md` and `strategy-memory/README.md`.
