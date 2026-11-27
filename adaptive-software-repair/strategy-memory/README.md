# Strategy Memory

Strategy Memory is an append-only, inspectable record of prior attempts. It is evidence to retrieve and assess, not an automatic policy, search service, learned model, or guaranteed solution. The current framework contains a format and procedures only; retrieval, ranking, deduplication, and validation are manual until a measured need justifies tooling.

## Files and record format

- `experiences.jsonl`: one JSON object per line; create/append records as attempts produce reusable evidence. Empty file is not required.
- `experience.example.json`: illustrative record, not an observed result and not valid evidence for an experiment.
- `skills/strategy-memory/SKILL.md`: how to consult and record experiences.

Each record should capture the task/revision, environment, agent condition, baseline evidence, problem, strategy choices, memory records considered, generated changes, validation/outcome, limitations, and transfer conditions. For adaptation studies, also preserve the decision trace: context/evidence available at material decision points, selected/deferred/omitted activity, concise rationale, observed result, and resulting plan update or justified non-update. Keep repository-specific facts distinct from transferable observations. Do not store source dumps, credentials, private data, or hidden benchmark fixes.

## Retrieval and use

Search existing records using task/problem terms and repository/language/tool context. Compare the mechanism and evidence, not just labels. Before applying a strategy, note matching conditions, differences, and cautions. Record IDs considered and whether each was reused, adapted, rejected, or not used, and whether it changed a decision. A record can be irrelevant or wrong; validate it against the current repository. Rejection or deliberate non-use can show context-sensitive judgment, but only if supported by recorded fit evidence.

## Evidence quality and learning claims

Store successes, failures, partial outcomes, and inconclusive attempts with the same context fields. Label unsupported interpretations and missing measures. Memory availability, successful retrieval, consideration, strategy change, and beneficial transfer are distinct events. Do not claim that memory improved performance or that the agent learned from experience unless a defined comparison and later retrieval/use support that claim. A retrieved record need not be followed; copying a strategy does not establish transfer quality.

Do not seed a controlled evaluation with records from its test tasks or reference solutions. Freeze and identify the retrievable memory corpus per condition so exposure is auditable.
