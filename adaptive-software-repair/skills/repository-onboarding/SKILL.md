---
name: repository-onboarding
description: Prepare a user-provided Git repository as a pinned submodule for a software repair experiment.
---
# Repository Onboarding

Use this procedure when a user provides a Git repository to prepare for an experiment in this thesis project. It adds or verifies a repository under the thesis root's `repos/` directory and gathers setup and baseline evidence for later study work. It does not select a defect task or run a repair attempt.

## Inputs and preflight

1. Obtain the repository URL from the user. Ask for an optional local project name; if omitted, infer a name from the final repository URL path (remove a trailing `.git`). Confirm an ambiguous or unsuitable inferred name before using it. The name must be a single safe directory name, not a path.
2. Validate that the URL is a usable Git remote and that the selected name does not escape `repos/`. Check whether `repos/<project_name>` already exists and inspect its registration, remote, commit, and working-tree state before taking action.
3. Confirm the current directory is the main thesis repository root. Use Git's reported top-level directory and verify that it contains this framework's `adaptive-software-repair/` and the intended `repos/` directory. If the agent is elsewhere, stop and move to or ask the user to open the thesis root before proceeding.
4. Inspect the main repository status and the target path. Do not modify, reset, clean, overwrite, or hide existing changes. If the target path exists but is not the expected registered submodule, or contains user data/changes, stop and ask how to proceed.
5. If an existing submodule is registered at the requested path, preserve its current pinned commit. Do not update it implicitly. If its URL or state conflicts with the requested repository, report the difference and ask the user before making any change.

## Register the repository

For a new, unused target path, add the supplied URL as a Git submodule at `repos/<project_name>`. Do not create a local `mutation-testing` branch or any other branch inside the submodule. The main thesis repository owns the submodule registration and the pinned submodule commit; a local branch inside the submodule is not preserved by that pointer.

Verify all of the following before reporting successful registration:

- `.gitmodules` contains the expected path and URL;
- the main repository recognizes `repos/<project_name>` as a submodule;
- the submodule is initialized and its `HEAD` resolves to a commit object;
- the main repository records the same commit as the submodule's checked-out commit;
- the submodule remote corresponds to the requested repository.

If a check fails, report the exact state and stop before attempting a repair that could change an existing checkout or pin. Never silently update an existing submodule to another commit. Do not commit changes in the external repository, and do not automatically commit changes in the thesis repository. Report the `.gitmodules` and gitlink changes for the user to review and commit.

## Inspect project setup

Inspect repository instructions and setup documentation, then identify and report:

- languages and high-level project structure;
- package and dependency managers and their lockfiles/manifests;
- required runtimes, versions, system packages, and platform constraints;
- test framework, test configuration, and documented test commands;
- Docker, compose, virtual environment, or other documented environment setup, if present;
- repository-specific setup requirements, including external services, credentials, data, or known constraints.

Do not infer a language, package manager, test command, or Docker requirement from convention. Prefer repository-provided instructions and configuration. Where evidence is incomplete or inconsistent, record the uncertainty instead of guessing. Do not expose credentials; report only that a credential is required.

## Establish a baseline where feasible

Record the exact submodule commit before baseline work. Determine test commands from the repository's own instructions/configuration and assess whether the required environment is understood, available, and safe to run. Execute baseline tests only when those conditions are sufficient; a test command discovered in documentation is not by itself proof that dependencies or services are ready.

For each command run, record the exact command, working directory, exit code, and relevant failure/result summary. Note runtime/dependency versions and known environment limitations. Distinguish test failures from installation, configuration, service, timeout, and infrastructure failures. If baseline execution is unsafe, unclear, or infeasible, do not improvise a destructive setup; state what remains unresolved and what information or environment is needed.

Recommend an isolated, reproducible working environment appropriate to the repository (for example, a separate worktree/clone, documented container, or project-native environment). Use the repository's setup guidance; do not impose Docker or modify the user's existing environment without authorization. Keep the experiment checkout and evaluator artifacts isolated as required by the chosen experiment protocol.

## Handoff

Summarize the repository URL, local path, registration verification, pinned commit, project structure and language, dependency/runtime requirements, test commands and baseline results (or why not run), environment recommendation, and unresolved setup questions. Preserve these details in the relevant experiment record when a study run is prepared. Then use [`../repository-analysis/SKILL.md`](../repository-analysis/SKILL.md) for task-focused analysis when repair work begins; this onboarding skill does not replace it.

## Safety boundaries

- Never run destructive Git commands such as `reset --hard`, `clean -fd`, or force operations as part of onboarding.
- Do not modify, reset, clean, or overwrite existing repository changes.
- Do not commit inside an external repository unless the user explicitly requests it.
- Do not automatically commit changes in the main thesis repository.
- If an action is ambiguous, destructive, or requires additional permissions, stop and ask the user.
- If setup or baseline testing is incomplete, clearly label it incomplete; do not claim successful setup or a passing baseline.
