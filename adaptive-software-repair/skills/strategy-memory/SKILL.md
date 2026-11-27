---
name: strategy-memory
description: Retrieve, assess, and record prior repair experiences without treating them as fixed recipes.
---
# Strategy Memory

## Before/during a task

1. Search `strategy-memory/experiences.jsonl` with task/problem terms and relevant repository, language, framework, or tool context.
2. Read plausible records and compare defect mechanism, evidence, and transfer conditions; do not rely on superficial label similarity.
3. For each material candidate, record ID, source/target task relation, matching conditions, differences/cautions, and disposition: reused, adapted, rejected, or not used. Record whether it changed a decision. A zero-result search is evidence to record when memory use is under study.
4. Use the record as a hypothesis to verify against current repository evidence. Do not copy a repair or skip validation because a prior attempt succeeded. Rejection is a potentially useful decision only when the fit assessment is evidence-based.

## After an attempt

1. Record an experience when it contains potentially reusable evidence, including failure or inconclusive outcomes. Use `strategy-memory/experience.example.json` as the field guide and `experiments/templates/experiment-record.md` as the run record.
2. Include task/revision, environment, agent condition, baseline, evidence, chosen and omitted activities, memory considered, generated tests/patch, validation, outcome, limitations, and transfer conditions. For adaptation studies, retain ordered decision events with context available before each consequential choice, concise rationale, observed result, and plan update or justified non-update.
3. Append exactly one valid JSON object per line to `experiences.jsonl`. Create the file if it does not exist. Validate JSON syntax and do not rewrite prior records silently. In controlled studies, separate experience recording from memory availability during an attempt. Memory-disabled conditions must not access or update the active agent-readable memory corpus. Experiences collected from these attempts may be stored in a separate research archive for later analysis or controlled corpus preparation.
4. Remove secrets, private data, full source text, and evaluator-only benchmark data. In controlled studies, never place target-task fixes or hidden oracle material in the seed corpus.
5. Claim learning or benefit only when later retrieval/use and an appropriate comparison support that claim.
