# Experiment Attempt Record

Create one record per attempt. Use stable IDs and retain raw logs, task package, patch, and evaluation output separately. Fill unknowns as `unknown` or `not available`; do not infer silently.

## Study and task

- Study ID / attempt ID:
- Date and timezone:
- Track: controlled benchmark / independent repository:
- Research question / primary outcome:
- Pre-run protocol/analysis plan reference and hash:
- Planned attempts/repeats and rationale:
- Repository URL, project, task ID:
- Buggy/base revision:
- Task package hash and agent-visible task wording/location:
- Inclusion rationale / predeclared exclusion criteria:

## Condition and agent

- Condition ID / factor under study:
- Agent host and version:
- Model ID/revision, provider, serving stack, quantization (if known):
- Configuration, system/developer/task prompt versions:
- Tools and permissions:
- Strategy Memory condition and exact retrievable record IDs/hash:
- Runtime, OS/container image digest, dependency/environment lock:
- Time/token/tool-call limits and observed usage:
- Random seed/run identifier (if available):

## Baseline and information boundary

- Setup and baseline commands, exit codes, logs:
- Buggy behavior observed:
- Pre-existing failures / environment issues:
- Independent oracle and evaluator-only artifact location:
- Leakage audit / excluded materials / leakage observed:

## Agent decisions and changes

- Key observations, hypotheses, unknowns:
- Activities selected, omitted, or deferred, with rationale:
- Strategy Memory entries retrieved/considered and disposition (reused, adapted, rejected, not used), with rationale:
- Generated tests and whether each fails on buggy baseline:
- Modified files / patch artifact:
- Agent outcome classification: success / partial / failure / blocked / inconclusive:

## Adaptivity evidence (complete for adaptivity studies)

- Ordered decision trace artifact/reference and hash:
- Trace coverage / missing decision points:
- Context evidence recorded before material selections:
- Selections/omissions and their stated rationale:
- Material new evidence and resulting retain/change/reorder/stop decisions:
- Strategy Memory corpus/version and exact retrieved record IDs:
- Source-to-target task/repository relation for considered experiences:
- Memory disposition and whether it changed a decision:
- Predefined coding guide/version:
- Independent reviewer judgments and agreement (if assessed):
- Process indicators with numerator, denominator, and missingness:
- Adaptivity limitations / events not assessable:

## Independent evaluation

- Validation commands and exact results:
- Generated tests on buggy and fixed/oracle version, when applicable:
- Independent acceptance result:
- Regression result / pre-existing failure distinction:
- Mutation analysis (if used): tool/version, scope, counts, runtime:
- Patch/test quality review method and result (if used):

## Interpretation

- Primary outcome and denominator contribution:
- Efficiency measures and unavailable data:
- Limitations, ambiguity, contamination, or deviations:
- Strategy Memory experience record ID (if written):
- Conclusion limited to this attempt:
- Follow-up question:
