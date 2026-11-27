---
name: mutation-testing
description: Decide whether mutation analysis is useful and interpret results from an established compatible tool.
---
# Mutation Analysis

1. State the question mutation analysis is expected to answer. Skip it if the result will not inform this task or study.
2. Check project compatibility and existing configuration; prefer an established tool already used by the project.
3. Select relevant files/operators based on the question. Record exclusions and rationale; avoid treating a large default scope as inherently better.
4. Record tool/version, command/configuration, runtime, target scope, and baseline test status.
5. Report killed, surviving, timed-out, invalid, and suspected equivalent mutants separately when the tool exposes them. Inspect representative survivors when useful.
6. Interpret results alongside test validity and repair outcomes. Mutation score alone is not test quality or repair correctness.
