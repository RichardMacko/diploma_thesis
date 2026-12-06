---
name: environment-setup
description: Select, establish, and verify an appropriate project environment and record its initial test baseline.
---
# Environment Setup

Use this procedure after repository onboarding, or when a task requires establishing a suitable project environment. It sets up an isolated or project-native environment, installs/synchronizes dependencies using repository evidence, runs the existing test suite where feasible, and records the initial baseline. It does not change project source or dependency declarations, select a repair task, or run repair work.

## Frame and inspect

1. Confirm the target repository path and exact commit/revision. Inspect its working-tree state before any setup; do not overwrite or hide existing changes. For experiment preparation, keep setup artifacts and evaluator-only files outside the agent-visible checkout as required by the protocol.
2. Read repository instructions and setup documentation. Inspect manifests, lockfiles, runtime/version declarations, CI configuration, test configuration, and platform-specific prerequisites. Reuse discovery evidence from onboarding, verifying it against the current checkout.
3. Inventory relevant tools and existing environments using available commands: runtime and version, package manager and version, environment/container tools, system libraries, and project-local or external virtual environments. Do not assume that a tool or environment exists because documentation mentions it.
4. Identify the documented dependency synchronization/install command and test command. Resolve inconsistencies from repository-owned evidence (for example, contributor documentation, CI, and lockfile configuration); state uncertainty rather than inventing commands.

## Select a setup strategy

Choose and briefly justify the least disruptive strategy that meets project and experiment requirements. Prefer, in order as applicable, the project's documented container/dev environment, its documented environment manager and lockfile workflow, or an isolated project-native environment. Reuse an existing environment only when its interpreter, dependencies, and provenance are understood and suitable. Avoid global installs and avoid changing the user's active environment.

Before acting, identify required tools or platform components that are missing, expected network/system changes, external services or credentials, and whether the selected setup is reproducible and sufficiently isolated. A missing optional tool does not automatically require installation: use a repository-supported equivalent only when evidence supports equivalence, otherwise report the blocker. Ask before global/system-level changes, destructive operations, or actions whose scope or safety is unclear. Do not install tools merely because they are preferred if an evidenced project-supported alternative is available.

## Establish and test

1. Record the pre-setup revision and working-tree state. Create/use the selected environment without modifying tracked project files. Do not change manifests, lockfiles, source, or existing environments to make setup convenient unless the user explicitly authorizes that change.
2. Install or synchronize dependencies using the repository's declared workflow and lockfile where available. Record exact commands and versions. If dependencies cannot be installed, diagnose whether the cause is a missing tool, unsupported platform/runtime, system prerequisite, network/service/credential issue, or project failure; stop or choose a documented alternative rather than silently broadening scope.
3. Verify the environment (runtime and relevant package-manager/dependency versions), then run the repository's documented existing test suite. If multiple documented suites are materially different, explain which are run or deferred. Do not run hidden/evaluator tests or expose controlled-benchmark oracle information.
4. Keep setup failures distinct from test failures, and both distinct from infrastructure/timeouts. Preserve relevant raw output or a stable log reference. Record pass/fail/blocked/not-run status and explain skips, warnings, partial coverage, and platform limitations. A passing platform-specific baseline does not establish coverage of tests skipped on that platform.
5. Recheck the repository status and revision. Report any generated or modified files; do not clean them automatically. If setup cannot safely complete, record what was completed, the blocker, and the required next step without claiming a successful environment or baseline.

## Record and hand off

For each command, record the exact command, working directory, exit code, and concise result. Record repository URL/path and commit, host/OS/platform, runtime and tool versions, environment location/type, dependency synchronization method and resolved versions or lock reference, test command/results, skips/warnings, raw-log reference, before/after working-tree status, and unresolved requirements. For experiment preparation, save a preparation record under `experiments/preparation/`; for an attempt, carry setup and baseline evidence into `experiments/templates/experiment-record.md`.

Summarize the selected strategy and why, commands/results, baseline classification, limitations, and unresolved setup questions. Keep environment setup distinct from task diagnosis and independent evaluation; follow the applicable experiment protocol for fresh checkouts, task isolation, and evaluator execution.

## Safety boundaries

- Never use destructive Git operations such as `reset --hard`, `clean -fd`, or force operations for setup.
- Do not modify or discard existing project changes; do not alter source, manifests, or lockfiles as a setup shortcut.
- Do not install system/global tools or change machine configuration without explicit user authorization.
- Do not expose credentials or place evaluator-only artifacts in agent-visible paths.
- Label incomplete setup and baseline evidence accurately; setup success is not proof of repair correctness.
