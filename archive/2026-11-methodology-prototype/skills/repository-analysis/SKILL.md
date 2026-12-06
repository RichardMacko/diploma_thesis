---
name: repository-analysis
description: Build a task-focused model of an unfamiliar repository and gather permitted evidence for diagnosis.
---
# Repository Analysis

1. Read repository-specific agent instructions and relevant project documentation.
2. Record working tree status and exact revision before any edits. Identify uncommitted user changes and avoid overwriting them.
3. Identify language/runtime, package/dependency tooling, project layout, likely entry points, and documented test/lint/type/build commands. Verify commands rather than guessing when feasible.
4. Trace the reported behavior through relevant implementation, callers, tests, fixtures, and configuration. Expand scope only when evidence requires it.
5. Inspect Git history only when available and permitted by the task/benchmark protocol.
6. Run a focused baseline when safe and useful. Record command, exit status, relevant output, environment, and pre-existing failures.
7. Evaluate the repository independently, even when no specific bug or task is provided. Identify promising areas for investigation, available techniques, and relevant skills. Choose the most useful next action based on evidence. Present your findings and proposed action, including its rationale, and ask for user approval.

8. After approval, execute the proposed action using the appropriate skill or tool. Evaluate the results, update your findings, and determine the next action. Continue this adaptive cycle until no worthwhile investigation remains. Do not stop after the initial repository overview. Analysis-only work does not modify source.
