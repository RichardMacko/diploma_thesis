# Controlled Benchmark Protocol

## Purpose and boundary

Evaluate agent work on a historical defect with a known independent oracle while preventing solution leakage. For BugsInPy, upstream task metadata may include buggy/fixed revisions, tests, setup information, and patches. The evaluator needs these artifacts; the agent must receive only the predeclared task package.

## Eligibility and preparation

1. Record benchmark source/revision, project, bug ID, candidate buggy/fixed revisions, and why the task fits the research question in evaluator-only notes.
2. Establish the required tools and dependencies in isolated environments using repository/benchmark setup evidence; use [`../../skills/environment-setup/SKILL.md`](../../skills/environment-setup/SKILL.md) for setup decisions and records where applicable. Reproduce the benchmark-provided target test on both versions before the agent run. Confirm the buggy version exhibits the target failure and the fixed version passes. If setup fails, target behavior is unclear, or results are unstable, exclude or classify the task as an environment/reproducibility failure before evaluation.
3. Record runtime, OS/container image digest, dependency versions, setup/test commands, exit codes, and raw logs. Pin or archive dependencies where permitted.
4. Build the agent-visible checkout from the buggy revision. Audit visible files, Git refs/logs/remotes, task wording, environment variables, and mounted paths for fix commits, patches, solution notes, hidden tests, or revealing metadata. Remove fix history when the study measures independent diagnosis and document the exact procedure.
5. Keep fixed checkout, hidden/reference tests, patch, and evaluator notes outside all agent-readable paths and tool output. Run the oracle only after the agent's patch/tests are frozen. Report any accidental disclosure; contaminated runs do not support an independent-diagnosis claim.
6. Freeze the visible task package and record its hash. Do not silently alter task wording between conditions.
7. Consider prior exposure from public benchmark descriptions, model training, or task identifiers. It may be impossible to prove that a model has never seen a public bug; record this limitation and avoid claims that require such proof.

## Attempt

1. Start from a fresh buggy checkout and declared memory condition for every attempt. Do not carry unrecorded patches or conversation state across runs.
2. Provide identical permissions, tools, host/model configuration, instructions, and resource limits across compared conditions, except for the factor under study.
3. Record all prompts/task files, tool-call logs where available, generated tests, patch/diff, commands, timing, and token/cost data. If a measure is unavailable, mark it unavailable rather than estimate without labeling it.
4. Freeze agent outputs before evaluating with the independent oracle.

## Evaluation and reporting

- Verify generated regression tests on buggy and fixed versions where feasible: does each fail for the target behavior on buggy and pass on fixed?
- Apply the submitted repair to a clean buggy checkout and run the independent acceptance suite. Record test commands, exit codes, timeouts, regressions, and partial results.
- Check whether the patch matches or functionally implements the reference repair only as a secondary evaluator-side analysis; do not expose the reference before outputs are frozen.
- Report task/run IDs, inclusion/exclusion, leakage, environment failures, missing evidence, and all attempts. Do not count infrastructure failures as agent repair failures without separate classification.
