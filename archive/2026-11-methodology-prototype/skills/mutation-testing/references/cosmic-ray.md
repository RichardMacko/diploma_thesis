# Cosmic Ray: Basic Workflow

This reference supports a focused, local Cosmic Ray run during repository analysis or test assessment. Mutation testing is diagnostic work, not repair: do not edit production code or tests to improve the score, commit setup changes, or treat the result as an independent correctness oracle.

Cosmic Ray mutates files on disk while jobs execute. Start from a known working-tree state, avoid concurrent edits or test runs in the same checkout, and check the diff afterward to ensure source was restored. Do not use destructive cleanup or overwrite existing configuration/session data. In controlled benchmark runs, obey the experiment protocol and keep evaluator-only artifacts and tests inaccessible.

## 1. Establish suitability and preserve the baseline

From the target repository, inspect its instructions, revision/status, Python version constraints, source/package layout, dependency manager and lockfiles, test configuration and documented test command. Inspect existing `cosmic-ray.toml`, other Cosmic Ray config, session databases, and generated reports before creating anything. Do not assume the repository root, source directory, import path, or test command.

State the question and select a small production module or package relevant to it. Cosmic Ray's `module-path` is a filesystem path relative to the command's working directory, not an import name. A file targets one module; a directory targets the package and its submodules. Exclude unrelated/generated/test code where needed. A focused scope limits runtime and makes survivors interpretable.

Run the repository's normal test command, from the correct working directory and in its intended project environment, before installing/running mutations. Record the exact command, environment, exit status, failures/skips, and relevant output. If the suite does not pass reliably, stop: resolve or classify that baseline issue before mutation analysis. A passing baseline is necessary but does not imply defect-free code.

Cosmic Ray also has a `baseline` command that invokes the configured test command without mutations. Run this after constructing the config as an additional check that Cosmic Ray launches tests correctly. Record it separately from the original baseline; do not substitute it for the repository's ordinary test baseline.

## 2. Choose and verify an isolated installation

Use the repository's dependency evidence, not a fixed priority list: inspect `pyproject.toml` and its tool sections, lockfiles, `Pipfile`, requirements files (including pip-tools input/output), and existing virtual environments. Tools may include uv, PDM, Poetry, Pipenv, pip-tools, or plain pip/venv. Determine the project-supported way to invoke its tests and whether the declared Python runtime is compatible.

Prefer an already available, suitable Cosmic Ray installation. Otherwise use an isolated tool environment, ideally outside the target checkout (or in an ignored, explicitly temporary location if external paths are impractical). Do not use `uv add`, `pdm add`, `poetry add`, `pipenv install`, edit requirements, or change lockfiles just to add Cosmic Ray. Do not install globally or alter the user's active environment. A dedicated virtual environment can be created with `python -m venv <external-tool-venv>` and Cosmic Ray installed there with that environment's `python -m pip install cosmic-ray`; use a version pin when the study or reproducibility requirement calls for one. Record why this strategy fits the repository. If installation requires global/system changes or conflicts with experiment constraints, stop and report the blocker.

Ensure Cosmic Ray's test command runs tests with the project's dependencies and Python interpreter. Installing Cosmic Ray into a separate environment does not install the target project's test dependencies. Use the repository-supported runner (for example, its `uv run`, `poetry run`, or project interpreter command) in `test-command`, or use an already suitable project environment if adding the tool there does not modify dependency declarations and is permitted. Do not assume a bare `pytest` resolves in the tool environment.

Verify the actual installed executable and version, for example with `cosmic-ray --version`, `cosmic-ray --help`, and `cr-report --help` (or equivalent invocation through the environment's executable path). Check availability of `new-config`, `baseline`, `init`, `exec`, report options, and optional `cr-html` for that installed version. Cosmic Ray CLI options vary by release; the examples below reflect the upstream basic tutorial and PyPI release documentation available when this reference was written, not a guarantee for every installed version. If installed help/docs differ, follow that version and record the difference. Do not silently switch to an unverified fork.

## 3. Create and validate configuration

Work from the directory intended as the test command's working directory, usually the repository root. If `cosmic-ray.toml` already exists, read and assess it; do not overwrite it. Otherwise, an interactive starting point may be generated with:

```text
cosmic-ray new-config cosmic-ray.toml
```

Confirm the command exists in installed help first. Answer its prompts using the observed project paths/commands, set the distributor to `local`, and inspect/edit the generated file. Manual TOML is appropriate when interaction is unavailable or a controlled, reviewable config is preferable. Adapt this shape to the actual project; it is not a paste-ready config for every repository:

```toml
[cosmic-ray]
module-path = "src/my_package/relevant_module.py"
timeout = 30.0
excluded-modules = ["**/generated/**"]
test-command = "<repository-supported test command>"

[cosmic-ray.distributor]
name = "local"
```

`module-path` can be a file, directory/package, or (where supported by the installed version) a list of paths. `timeout` is seconds allowed per test invocation; choose it from observed test duration with headroom, accounting for slower mutation runs, rather than copying the illustrative value. A timeout is reported as a test failure by the tool and is not automatically a killed mutant. `excluded-modules` uses glob patterns in documented Cosmic Ray configurations; verify matching behavior for the installed release and avoid broad exclusions without rationale. Quote the complete test command as a TOML string and preserve required shell quoting/options. Ensure imports resolve and tests execute from the intended working directory.

The local distributor is the ordinary default and needs no workers. Check configuration syntax through the available command/run rather than assuming it is valid. Run the project's ordinary test command again if configuration or environment setup could have changed its execution context, then run Cosmic Ray's non-mutating baseline if supported:

```text
cosmic-ray baseline cosmic-ray.toml
```

Consult `cosmic-ray baseline --help` or `cosmic-ray --help` for the installed syntax (some releases expose global options). If this check fails, diagnose command, imports, environment, and working directory before proceeding. Do not reinterpret a Cosmic Ray invocation/setup error as evidence about mutant detection.

## 4. Initialize a session and execute

Choose a new session path, for example `session.sqlite`, and check that it does not already exist. `init` creates/reinitializes the session database; the upstream tutorial warns that initialization rewrites the chosen session file. Never use `--force` or run initialization over a valuable session. If the desired path exists, inspect it and choose a distinct new path unless the owner explicitly authorizes replacing it. Keep session/report artifacts outside tracked paths when practical, or confirm their generated status is acceptable; do not commit them.

The upstream basic workflow uses:

```text
cosmic-ray init cosmic-ray.toml session.sqlite
cosmic-ray exec cosmic-ray.toml session.sqlite
```

Check installed help for exact argument ordering/options first. Record the complete commands, working directory, tool version, config, and session path. Execution may be long because tests run for each mutation. Monitor progress and resource use; stop deliberately if the run is unsafe or no longer useful, and report pending jobs rather than claiming a complete result. If config, target code, or tests change, treat the old session as stale and use a new session after checking for path collisions.

The older procedure recommended committing before execution to protect against mutation restoration problems. This thesis workflow must not commit target changes. Instead, preserve the original baseline/status and avoid concurrent edits; after execution, inspect `git status` and the diff for every targeted source file. If Cosmic Ray left a mutation or any unexpected edit, stop and report it. Do not automatically discard/revert changes, since they may include user work.

## 5. Report and inspect results

Generate the standard text report:

```text
cr-report session.sqlite
```

Check `cr-report --help` for version-specific options. Depending on release, `--show-pending` can display individual jobs that have not completed; use it when needed to distinguish incomplete work. If the installed package provides `cr-html`, an HTML report can be written to a new, verified output path, for example:

```text
cr-html session.sqlite > report.html
```

Check `cr-html --help`/availability before use and do not overwrite an existing report. Reports may show each job's module, mutation operator/occurrence, worker outcome, test outcome, total/completed jobs, and survivor count. Save relevant output or a stable report location. Inspect representative survivors, particularly mutations in the behavior under investigation; use source context and intended behavior rather than score alone.

Interpret statuses cautiously:

- **Killed:** test execution detected the mutant (usually tests failed). This demonstrates sensitivity to that particular change, not assertion validity or overall correctness.
- **Surviving:** test execution passed with the mutant. Review whether the mutation represents relevant behavior, whether code is reachable, and whether a focused assertion is missing.
- **Timeout/error/invalid or abnormal worker outcome:** investigate separately. Distinguish expected behavioral divergence from test timeout choices, crashes, import/configuration problems, and infrastructure failures; do not classify all such jobs as killed or survivors.
- **Pending/incomplete:** no final conclusion; report the denominator and unfinished jobs. Do not present a partial score as a full run.
- **Equivalent or irrelevant candidate:** a mutation may not change observable behavior for the intended contract. Treat equivalence as a reviewed hypothesis, not an automatic excuse to ignore a survivor.

Use worthwhile survivors to choose a next action: generate a narrow test from established requirements, investigate an ambiguous/possibly defective behavior, or conclude that this mutation set offers no actionable evidence. Keep such test generation and any later repair as separate activities with separate changes and validation. Do not alter the code under test during this workflow.

## Optional: HTTP distributor

Use HTTP distribution only when a useful focused run is too costly locally and separate workers can be safely provisioned. It is not required for the basic workflow. Follow the installed release's distributed-work tutorial and verify its exact config/worker CLI. Upstream documentation illustrates `[cosmic-ray.distributor] name = "http"`, `[cosmic-ray.distributor.http] worker-urls = ["http://127.0.0.1:9876"]`, and `cosmic-ray http-worker --port 9876 --host 127.0.0.1`. Start workers before `exec`; each worker must have its own isolated writable copy of the code under test because mutations modify files on disk. Never let concurrent workers mutate the same checkout. Protect endpoints from untrusted networks because workers execute configured test commands. Record worker topology and versions. Unless these isolation, network, and reproducibility conditions are met, remain with local execution.

## Report record

Capture at minimum: repository revision and pre/post worktree status; Python/runtime, dependency manager/environment and Cosmic Ray version; installation strategy; ordinary baseline and Cosmic Ray baseline commands/results; exact config contents or preserved config reference; target module(s), exclusions and rationale; timeout and distributor; session/report paths; exact init/exec/report commands and exit codes; completed, killed, surviving, timed-out, failed/invalid, and pending counts where available; notable survivors and interpretation; infrastructure limitations; and whether any follow-up test/defect investigation is warranted. For a study attempt, carry this evidence into the experiment record and decision trace required by its protocol.

## Version references

- [Cosmic Ray basic tutorial](https://cosmic-ray.readthedocs.io/en/latest/tutorials/intro/index.html)
- [Cosmic Ray distributed tutorial](https://cosmic-ray.readthedocs.io/en/latest/tutorials/distributed/index.html)
- [Cosmic Ray on PyPI](https://pypi.org/project/cosmic-ray/)

The old use-case examples are source material only. In particular, their fork-specific installation, dependency-file edits, commit step, unconditional `init --force`, and assumption that every release has identical CLI syntax are not adopted here.
