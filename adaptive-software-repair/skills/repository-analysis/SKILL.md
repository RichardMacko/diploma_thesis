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
7. Report facts, hypotheses, unknowns, and the next evidence-gathering action. Analysis-only work does not modify source.
