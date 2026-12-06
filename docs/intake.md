# Task intake: from a repository to a reviewed, runnable task

`asr.intake` prepares research tasks so that nobody has to hand-write `task.toml` / `oracle.toml`.
It is curator-side code: it may read fix commits, and it writes `oracle/` and `intake/`. The
agent only ever sees an approved `tasks/<id>/task.toml`.

## Two modes, one workflow

| | Historical mode | Exploratory mode |
|---|---|---|
| Task source | a fix commit in Git history (`TaskSource(kind="commit")`) | a suspected problem at a revision (`TaskSource(kind="finding")`) |
| Buggy revision | first parent of the fix | the scanned revision |
| Oracle | the fix's own tests, transplanted and verified | none; the agent's failing test confirms or refutes the finding |
| Evaluation | `asr.evaluation` (hidden) | outcome `confirmed` / `unconfirmed`; repair kept as a patch |
| Status | **implemented (F1)** | **planned (F6)**: `service.scan` / `create_task_from_finding` exist and raise `NotImplementedError` |

Both modes produce a draft, go through the same review (`service.review_data`), and are approved
or rejected through the same calls. The experiment pipeline (`asr run`) is identical for both.
Historical tasks will also be used to *measure* the exploratory scanner: scanning a revision
before a series of known fixes shows how many of those later-fixed locations it finds.

## Workflow (terminal; the web UI will call the same `asr.intake.service` functions)

```bash
asr repo add https://github.com/agronholm/anyio.git --split development   # mirror + detected environment
asr repo env anyio --rev 623a480                       # what would be installed for a revision (no execution)
asr repo candidates anyio --since 2025-06-01          # ranked candidates (offline, from the mirror)
asr repo verify anyio 46b9422                          # optional: verify one commit, no draft
asr repo survey anyio --since 2025-06-01               # verify all candidates -> intake/surveys/
asr task create anyio --commit f6a15f6 --title "..." --description-file report.txt
asr task review anyio-623a480                          # interactive: edit, approve, reject
asr task approve anyio-623a480 --yes                   # non-interactive alternative
asr run anyio-623a480                                  # drafts are refused unless --allow-draft
```

The test environment is detected per revision (phase F2, below). A fixed environment copied
from an existing task (`--env-from-task`, the F1 behaviour) remains possible; `--detect-env`
switches a registered repository back to detection. Until phase F3 the bug description is given
by hand (`--title`, `--description-file`, or edited during review).

## Historical mode in detail

1. **Mining** (`intake/mining.py`): `git log --first-parent --numstat` on the mirror. A commit is a
   candidate if it changes library source *and* tests and its message uses interruption-safety
   vocabulary (score >= 2). The ranking score and every reason for it are recorded:
   vocabulary weights, fix wording, changelog entry, change size, and mutation relevance (how many
   mutants our operators create in the functions the fix changed). Penalties catch flaky-test
   fixes, timeout tuning, docs and feature wording. Commits that are already the oracle of an
   existing task are marked.
2. **Verification** (`intake/verify.py`): snapshots of the fix and of its first parent; every
   test-side change of the fix (added/modified/deleted/renamed files, including `conftest.py`) is
   transplanted onto the parent; the changed test modules run on both; fail-to-pass tests are
   re-run (`--reruns`, default 3 runs in total) on both sides. Each stable fail-to-pass test is
   classified by its failure on the buggy revision: *bug signal* (assertion, exception, timeout)
   or *API change* (ImportError, missing attribute, unexpected keyword, ...). Hidden tests are
   recorded per test function (all parametrisations run at evaluation time).
   Verdicts: `verified`, `verified-with-warnings`, `rejected` (`no-test-modules`,
   `buggy-collection-error`, `no-fail-to-pass`, `api-change`, `flaky`), `inconclusive` (the run
   on the buggy revision hit the overall timeout - possibly a hang, no per-test results),
   `environment-failure`, `blocked` (an environment blocker the curator has not accepted;
   nothing is executed).
3. **Draft** (`intake/drafts.py`, `intake/service.py`): `intake/tasks/<id>/intake.json` is the
   single source of truth; `tasks/<id>/task.toml` (status `draft`) and `oracle/<id>/oracle.toml`
   are rendered from it.
   * Task id: `<project>-<buggy revision>`. The id is agent-visible, so an id containing the fix
     commit id is refused.
   * `source_hints` policy: `issue` (default; files named in the description or defining the
     identifiers it mentions), `oracle-files` (files the fix changed: localisation given), `none`.
   * Regression tests and the style reference reach the agent's prompts, so with `issue`/`none`
     they are derived from the hints (test modules named after hinted files), never from the fix.
   * Split: the repository's default split, confirmed at review.
4. **Review / approval** (`intake/terminal.py` over `service.review_data/update_draft/approve/reject`).
   The review shows: repository and commit, links (commit, PR; issue from F3), the agent-visible
   description, a hidden explanation (functions changed by the fix, applicable mutants,
   fail-to-pass tests with their failure on the buggy revision), relevant files, environment and
   verification, uncertainties, and the leakage report. Hand edits of the draft `task.toml`
   (title, report, hints, split) are synced into the record before every review and approval.
   Approval requires: verified oracle, a description, no blocking leakage finding, and explicit
   acknowledgement of leakage warnings.

### Environment detection (`intake/profile.py`, phase F2)

The environment is detected from the **buggy revision** of each candidate (never from the fix,
because the resulting `[environment]` table is part of the agent-visible `task.toml`). Only
files in the mirror are read; nothing is executed.

| Aspect | Rule |
|---|---|
| Python | newest version listed in the classifiers (within 3.9-3.14 and `requires-python`) that was released at least one year before the commit, so date-bounded dependencies have wheels for it |
| Dependencies | runtime dependencies + test dependency groups (PEP 735, `include-group` resolved) + test extras + all *feature* extras (e.g. `anyio[trio]`; not docs/lint/typing) + requirements files (`requirements*.txt`, `requirements/test*.txt`, `-r` followed, `-e .[x]` expanded) + `pytest`, `pytest-timeout` |
| Date bound | `uv pip install --exclude-newer <first day of the next month>`: old revisions get the libraries of their time (this removes the pytest-9 failures of the F1 survey) and one image serves all commits of a month |
| Layout | `src/<pkg>` -> `PYTHONPATH={work}/src`, otherwise `{work}` |
| Own pytest plugins | `pytest11` entry points -> `-p <module>` (entry points do not exist without installation) |
| Install mode | `pythonpath` (default) or `package` when the package reads its own distribution metadata (`importlib.metadata.version("<name>")`): before each run a *copy* of the sandbox is installed with `--no-deps --no-build-isolation --offline`, so build artefacts never enter the agent's diff (an editable install would write into the sandbox) |
| Blockers | `native-extension` (C/Cython/Rust: extension modules, maturin/scikit-build/meson backends, `.pyx`), `services` (service containers in CI workflows, docker-compose), `python-version` (no supported version satisfies `requires-python`), `no-metadata` |
| Warnings | system packages installed in CI (`apt-get install`), dynamic dependencies, no test dependencies found |

A candidate whose profile has a blocker the repository has not accepted gets the verdict
`blocked`. `asr repo add <url> --accept-blocker <kind>` records the curator's decision in the
registry; `--python`, `--install`, `--timeout` and `--per-test-timeout` are stored as
`env_overrides`. The profile is stored in the verification record (`environment_profile`) and
shown in the review (uncertainties list its warnings and accepted blockers).

Validation (`intake/validation/f2-environment-2026-12-06.json`): with detected environments, all
8 checked fixes verify - anyio `f6a15f6` (reproduces the manual oracle's hidden test exactly),
`9369d80`, `f8b9f01`, `97827b0` (three former F1 environment failures) and httpcore `31a4a56`,
`7ddb4ca`, `7b04cda`, `c353ce2` (Python 3.9-3.11, dependencies from 2022-2024).

Image hash compatibility: `installer`, `exclude_newer` and the pinned uv version (`uv==0.13.13`)
enter the Docker image spec only when set, so the F0/F1 tasks keep their image
(`asr-env:cc45a4b8df96`).

### Leakage check (`intake/leakage.py`)

* **block**: the fix commit id (7+ characters), the fix's PR reference/URL, oracle vocabulary in
  agent-visible text (including the task id);
* **warn**: identifiers/keywords the fix *added* that do not occur in the buggy version of the
  changed files (e.g. `finally` when the fix introduces the first `try/finally`);
* **info**: relation of `source_hints` to the files the fix changed.

Limitation: the check is lexical. If the buggy file already uses the fix's vocabulary (anyio
`f6a15f6`: `CancelScope(shield=True)` and `checkpoint_if_cancelled()` already occur in a sibling
method), a description such as "shield the cleanup" is *not* flagged. The human reviewer remains
responsible; phase F3 adds a model-based check.

## What is versioned

| Versioned (small, evidence) | Not versioned (git-ignored `workspace/`) |
|---|---|
| `intake/repos/<project>.toml` - registry | mirrors, sandboxes |
| `intake/tasks/<id>/intake.json` - full curation record | `workspace/projects/<p>/intake/verify/<sha>/executions/` - pytest logs, JUnit XML |
| `intake/tasks/<id>/fix.diff` - the fix (diffs > 200 kB are omitted) | `workspace/projects/<p>/intake/candidates.json` - mining cache |
| `intake/tasks/<id>/review.md` - review snapshot at approval | |
| `intake/surveys/<project>-<date>.json` - verdict of every candidate | |
| `intake/validation/*.json` - phase validation evidence | |
| `tasks/<id>/task.toml`, `oracle/<id>/oracle.toml` | |

## Compatibility

All new `task.toml` fields are optional (`status` = `ready`, `mode` = `historical`,
`bug.source` = `manual`, `bug.hints_policy` = `unspecified`, `environment.install` =
`pythonpath`). New environment fields enter the Docker image hash only when they differ from
their defaults, so existing images and recorded runs stay valid (`tests/test_compat.py`). Intake
never overwrites a task or oracle it did not create, nor an approved task.

## Phase status

| Phase | Content | Status |
|---|---|---|
| F0 | schema, intake skeleton, isolation, compatibility | done |
| F1 | mining, verification, drafts, terminal review/approval | done |
| F2 | profile + installation (`uv` in Docker, date-bounded dependencies, package install, blockers) | done |
| F3 | GitHub issue/PR/changelog retrieval, model-based description + leakage check | planned |
| F4 | end-to-end runs on intake tasks (anyio, httpcore) | planned |
| F5 | web UI wizard over `asr.intake.service` | planned |
| F6 | exploratory mode (scan, findings, confirmed/unconfirmed outcomes) | planned |
