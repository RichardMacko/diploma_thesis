# Independent Repository Protocol

## Task definition

Use a real repository issue, regression, or behavioral requirement with an outcome that can be checked independently. Do not select an arbitrary repository with no known defect or acceptance criteria.

1. Record repository URL, exact commit, issue/requirement source, and task selection rationale.
2. Before the agent run, define expected behavior and acceptance criteria from evidence available to a normal contributor. Preserve evaluator-only tests or checks if they would reveal the solution.
3. Record which information is agent-visible. Do not include a reference patch or maintainer notes unless the research question explicitly evaluates that information.
4. Establish a clean baseline: use [`../../skills/environment-setup/SKILL.md`](../../skills/environment-setup/SKILL.md) when the required environment is absent or uncertain, then record environment, setup/test commands, results, pre-existing failures, and reproduction evidence. Distinguish setup/infrastructure failures from test failures.
5. Run each condition from a fresh checkout with matched settings; freeze agent outputs before independent evaluation.
6. Evaluate with predeclared acceptance checks and regression tests. Explain evaluator judgment when no automated oracle exists.
7. Record task ambiguity, repository changes since task selection, outside assistance, leakage, and threats to validity.

Independent-repository findings complement controlled benchmarks; they do not have the same oracle strength or repeatability by default.
