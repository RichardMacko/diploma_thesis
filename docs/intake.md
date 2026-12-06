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
| Status | **implemented (F1)** | **implemented (F6)**: `service.scan`, `create_task_from_finding`, `scan_recall` |

Both modes produce a draft, go through the same review (`service.review_data`), and are approved
or rejected through the same calls. The experiment pipeline (`asr run`) is identical for both.
Historical tasks are also used to *measure* the exploratory scanner: scanning the buggy revision
of each known fix shows how many of the later-fixed functions it flags (`asr repo scan-recall`).

## Workflow (terminal or web UI; both call the same `asr.intake.service` functions)

```bash
asr repo add https://github.com/agronholm/anyio.git --split development   # mirror + detected environment
asr repo env anyio --rev 623a480                       # what would be installed for a revision (no execution)
asr repo candidates anyio --since 2025-06-01          # ranked candidates (offline, from the mirror)
asr repo verify anyio 46b9422                          # optional: verify one commit, no draft
asr repo survey anyio --since 2025-06-01               # verify all candidates -> intake/surveys/
asr task create anyio --commit f6a15f6                 # description: issue -> changelog -> model
asr task create anyio --commit f6a15f6 --provider claude-code   # + model description / leakage check
asr task describe anyio-623a480 --source model --provider claude-code   # regenerate the description
asr task check-leakage anyio-623a480 --provider claude-code             # model-based leakage check
asr task review anyio-623a480                          # interactive: edit, approve, reject
asr task approve anyio-623a480 --yes                   # non-interactive alternative
asr run anyio-623a480                                  # drafts are refused unless --allow-draft

# exploratory mode (F6)
asr repo scan anyio [--rev <revision>] [--min-confidence medium]   # static, nothing executed -> intake/scans/
asr repo scan-recall anyio                             # scanner recall on known fixes -> intake/validation/
asr task from-finding anyio <finding-id>               # draft without oracle (+ environment check)
```

The test environment is detected per revision (phase F2, below). A fixed environment copied
from an existing task (`--env-from-task`, the F1 behaviour) remains possible; `--detect-env`
switches a registered repository back to detection. The bug description is retrieved
automatically (phase F3, below) or given by hand (`--title`, `--description-file`, or edited
during review).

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

### Bug descriptions (`intake/describe.py`, `intake/github.py`, phase F3)

| Priority | Source | Rule |
|---|---|---|
| 1 | **issue** | the GitHub issue the fix declares as fixed: closing keyword (`Fixes #N`) in the PR body or the commit message, or an issue URL of the same repository. The PR is found from the commit subject `(#N)` or `GET /commits/<sha>/pulls`. The PR body itself is never used (it describes the fix). Issue-template comments are removed. |
| 2 | **changelog** | entries the fix added to changelog files (`- Fixed X when Y`), RST markup removed, turned into a short report |
| 3 | **model** | only with `--provider`: a model writes the report from the commit message, changelog/issue text, the failure messages of the hidden tests on the buggy revision (never their names) and the *source* diff of the fix (never the test diff), with instructions to describe only observable behaviour and a list of identifiers the fix introduced |

`--describe auto` (default) takes the first available source; `--title`/`--description-file`
mean `manual`. All retrieved candidates are kept in the record, shown as alternatives in the
review (`[c]` switches) and can be regenerated (`asr task describe`).

* **Redaction**: the fix commit id and the fix PR reference/URL (including RST links and "PR
  by @user") are removed from every retrieved text; the review lists what was removed.
* **Links stay curator-side**: the issue number/URL is shown to the reviewer but never written to
  `task.toml` - from the issue the agent could find the fixing PR.
* **GitHub access**: unauthenticated REST (60 requests/hour); `GITHUB_TOKEN` is used when set and
  is never stored; responses are cached in `workspace/projects/<p>/intake/github/`; generic
  User-Agent. A rate limit is recorded as a retrieval error and the next source is used.
* **Model-based leakage check** (`asr task check-leakage`, `[m]` in the review, automatic at
  `task create --provider`): a model compares the description with the source diff of the fix and
  answers `none` / `hint` / `reveals` with quoted findings. `hint`/`reveals` become leakage
  *warnings* (acknowledged at approval); the verdict is tied to a hash of the description and is
  reported as stale after every edit. Model calls are recorded in `intake/tasks/<id>/llm/`.

Validation (`intake/validation/f3-descriptions-2026-12-06.json`, transcripts in
`intake/validation/f3-llm/`, 3 model calls, $0.034): anyio `f6a15f6` has no linked issue (PR
#1316 has no closing keyword) -> changelog description, lexically clean; httpcore `31a4a56`
-> issue #642; httpcore `7ddb4ca`, `c353ce2` -> changelog (PR reference redacted). The model
check rates the hand-written description of `anyio-tempdir-cleanup-cancel` as a **hint**
(pointing at the correct context-manager behaviour narrows the solution space) and also the
model-written description (the expected behaviour "cleanup completes, cancellation still
delivered" mirrors the fix). Lexical warnings appear for changelog words the fix introduced
(`clean`, `streaming`) - expected false positives that the reviewer acknowledges.

### Leakage check (`intake/leakage.py`)

* **block**: the fix commit id (7+ characters), the fix's PR reference/URL, oracle vocabulary in
  agent-visible text (including the task id);
* **warn**: identifiers/keywords the fix *added* that do not occur in the buggy version of the
  changed files (e.g. `finally` when the fix introduces the first `try/finally`);
* **info**: relation of `source_hints` to the files the fix changed.

Limitation: the check is lexical. If the buggy file already uses the fix's vocabulary (anyio
`f6a15f6`: `CancelScope(shield=True)` and `checkpoint_if_cancelled()` already occur in a sibling
method), a description such as "shield the cleanup" is *not* flagged. The model-based check
(F3, above) covers meaning; the human reviewer remains responsible.

## Web wizard (phase F5)

`asr web` -> **Intake** (`http://127.0.0.1:8765/#/intake`). The pages call `/api/intake/...`
(`asr/web/intake_api.py`), a thin layer over `asr.intake.service`, so the terminal and the web UI
see the same tasks, run the same checks and write the same records.

| Page | Content |
|---|---|
| Intake | register a repository (URL, default split, detection, accepted blockers); repositories; drafts / ready / rejected tasks; background jobs |
| Repository | detected environment of any revision (profile, blockers, warnings); mining with score reasons; "verify oracle and create draft" with description source, model, hints policy, split |
| Job | live log of a long operation (cloning, Docker verification, model calls) and a link to its result |
| Review | the seven review sections. Curator-only data (fix commit, PR/issue links, hidden tests, files changed by the fix) is shown in dashed boxes marked *curator only*. Draft editing: title/report, hints, split; switch to an alternative description; regenerate from issue/changelog/model; run the model-based leakage check. Approve (leakage warnings need an explicit checkbox) or reject with a reason. |

Long operations run as background jobs inside the server process (jobs are kept in memory; the
records they write are on disk as usual). The server binds to 127.0.0.1; every input is
validated (project/task/commit patterns, https/git URLs only, provider whitelist). The experiment
monitor still lists and starts only approved (`ready`) tasks.

## End-to-end validation (phase F4)

Two tasks were created entirely by intake (`asr task create` -> curator review -> `asr task
approve`) and run with the unchanged experiment pipeline (`asr run`, Claude Code / Sonnet). The
curator steps were done by Claude on the user's instruction to proceed autonomously; this is
recorded in each task's history.

| Task | Source | Curation | Experiment |
|---|---|---|---|
| `anyio-d517ee1` (fix `f8b9f01`, asyncio Lock/Semaphore waiters after cancellation; development) | changelog | lexical + model check flagged the mechanism ("cancelled waiters left queued during release") -> rewritten to the symptom (`tasks_waiting` stays 1, later acquires hang) -> model check: none | **agent-completed**: test reproduces, repair validated, hidden tests pass on the repair, regression clean; upstream mutants of the fix: agent test 12/14, hidden tests 0/14 (`results/anyio/f4-anyio-d517ee1-1`) |
| `httpcore-bfe97bc` (fix `c353ce2`, pool timeout 0; held-out) | model (changelog "Fix pool timeout edge-case." too vague) | the model description described a race and was rated a hint; the hidden test shows a simpler symptom (pool timeout 0 fails on an idle pool) -> rewritten -> model check: none | **agent-incomplete**: the agent test reproduces the bug but 2 of 6 cases also fail on the upstream fix (over-specified); no repair passed it (`results/httpcore/f4-httpcore-bfe97bc-2`) |

Defects found by the end-to-end runs and fixed in F4:

1. issue retrieval took `#123` from an example `Fixes #123` inside an HTML comment of the PR
   template -> comments stripped before parsing; issues closed more than a day before the fix
   are skipped;
2. the model-based leakage verdict was stale immediately (GitHub `\r\n` line endings changed by
   the TOML round trip) -> line endings normalised in retrieved text and in the description hash;
3. multi-author changelog credits "(PR by @a, @b and @c)" were not removed -> generalised;
4. a repair answer whose edit had no `file` crashed the experiment (`KeyError`, run
   `f4-httpcore-bfe97bc-1`, kept as evidence) -> malformed repair answers are failed attempts
   (`asr.agent.repair._reply`, regression test in `tests/test_pipeline_e2e.py`).

Observations: a model-written description needs the same scrutiny as a changelog (it was partly
wrong); hidden upstream tests can be weak at killing mutants of their own fix (0/14 for
`f8b9f01`), which supports measuring test quality by mutation rather than by the oracle alone.

## Exploratory mode (phase F6)

Exploratory tasks come from a suspicion, not from history: there is no fix and therefore no
oracle.

```
scan (static) -> finding -> create_task_from_finding (environment check) -> review -> approve
              -> asr run -> outcome confirmed | unconfirmed (+ repair kept as a patch)
```

**Scan** (`asr.intake.scan`, `asr repo scan`). The scan reads every source file of a revision with
`git show` and checks each async function with `ast`. Nothing is executed. The rules are the
counterpart of the mutation operators: each one flags a place where the protection that an
operator would remove is missing.

| Rule | Flags | Confidence |
|---|---|---|
| `unshielded-cleanup-await` | `await` in `finally` or in a cancellation handler, outside a shielded scope | medium if the awaited call is a cleanup, else low |
| `cleanup-after-await` | a cleanup call (close/release/...) after an `await` in the same block, not in `finally` | medium if something was acquired before, else low |
| `state-restore-after-await` | `self.x` changed before an `await` and set again after it, not in `finally` | medium |
| `swallowed-cancellation` | a handler that catches cancellation (`BaseException`, `Cancelled`, bare `except`) and never re-raises | medium (bare `except`: low) |
| `interruptible-cleanup-method` (rules v2) | the first await of an async cleanup method (`aclose`, `cleanup`, `__aexit__`, ...) is not shielded | medium if the awaited expression performs a cleanup, else low |

The scanner treats an `await` as shielded when it sits inside `CancelScope(shield=True)`,
`move_on_after(..., shield=True)`, a context manager whose name contains "shield" (for example
httpcore's `AsyncShieldCancellation()`), or `asyncio.shield(...)`.

A finding id is a hash of (file, function, rule, statement), so the same code keeps the same id
across revisions. Scans are stored in `intake/scans/<project>-<revision>.json` together with
`rules_version`.

**Draft** (`asr task from-finding`, or the web page's "draft task" button). The draft has
`mode = "exploratory"`, `bug.source = "finding"` and `bug.hints_policy = "finding"`. Its source
hint is the flagged file. The description states the location, the suspicion, and that the
suspicion is unconfirmed. The finding id is not shown to the agent.

There is no fix to verify, so verification only checks the environment. The reference test
module(s) of the flagged file run once at the scanned revision in the detected environment. The
result is one of:

- `environment-ok`: pre-existing failures are listed;
- `no-tests`: nothing to run, so the environment is unverified; this does not block approval;
- `environment-failure` or `blocked`: these block approval.

Approval needs no oracle. Description regeneration and the model-based leakage check are
refused because there is no fix to leak.

**Outcome** (`asr run`). The pipeline is unchanged up to the review stage. After it:

- `outcome.exploratory.verdict` is **`confirmed`** when the agent's test fails stably at the
  scanned revision, and **`unconfirmed`** otherwise;
- a validated repair is kept as `patches/repair.diff` (`outcome.exploratory.repair_patch`);
- the hidden-evaluation stage is skipped ("exploratory task: there is no oracle");
- the report has an "Exploratory outcome" section.

A confirmation is still a claim by the agent's own test, and a human must judge whether the test
exercises a real defect.

**Measuring the scanner** (`asr repo scan-recall`). For every known fix, the command scans the
buggy revision (restricted to the source files the fix changed) and checks whether any finding
lies in a function the fix changed. By default, the known fixes are the oracles of tasks plus
the verified survey candidates. A hit means the scanner would have pointed a curator at the
later-fixed code before the fix existed. The measure is deliberately coarse:

- a hit does not require that the finding describes the same defect;
- `findings_in_changed_files` is recorded per fix as a noise indicator.

| Rules | anyio (development, 17 fixes) | httpcore (held-out, 1 fix) | Findings at HEAD (anyio / httpcore) |
|---|---|---|---|
| v1 (4 rules) | 4/17 | 0/1 | 37 / 5 |
| v2 (+ `interruptible-cleanup-method`) | **8/17** | 0/1 | 62 / 23 |

Rule v2 was added after inspecting the anyio misses (development split only). Four of the
missed fixes shielded the body of a cleanup method. The rule is the counterpart of the
`remove-shield` operator. Recall rose from 4 to 8 of 17, at the cost of more findings (37 -> 62
on anyio). The held-out httpcore fix (pool timeout handling) is outside the rules' bug classes
and stays a miss. Neither project was used to tune v1.

The remaining misses are mostly changes inside anyio's own cancellation machinery
(`CancelScope`, `TaskGroup`, `WorkerThread`), which static rules about *using* cancellation do
not cover. Evidence: `intake/validation/f6-scan-recall-<project>-2026-12-06-v1.json` and
`...-v2.json`.

**End-to-end validation.** One exploratory task went through the full chain:

1. **Scan:** anyio at `f6a15f6`, finding `f713c98d56f` (`interruptible-cleanup-method`, medium
   confidence) in `StapledByteStream.aclose()`.
2. **Draft:** `asr task from-finding` created the draft. The environment check passed
   (`tests/streams/test_stapled.py`, 35 tests).
3. **Curation:** the finding was checked by reading the code, then the draft was approved. This
   step was done by Claude on the user's instruction; the task history records it.
4. **Run:** `asr run` with Claude Code / Sonnet took 5 minutes and cost $0.35. The finding was
   **confirmed**.

The agent's test uses a send stream whose `aclose()` checkpoints or raises. In that case the
stapled receive stream is never closed. This holds for `StapledByteStream` and
`StapledObjectStream`, and the scanner had flagged both. The `try/finally` repair passed
validation and is kept as `patches/repair.diff`. Mutation score 1.0 (6/6), regression clean.

Reading the test, the reproduction is legitimate. Whether upstream treats it as a bug was not
tested; nothing was reported. Evidence: `results/anyio/f6-anyio-f6a15f6-713c98-1`.

## What is versioned

| Versioned (small, evidence) | Not versioned (git-ignored `workspace/`) |
|---|---|
| `intake/repos/<project>.toml` - registry | mirrors, sandboxes |
| `intake/tasks/<id>/intake.json` - full curation record | `workspace/projects/<p>/intake/verify/<sha>/executions/` - pytest logs, JUnit XML |
| `intake/tasks/<id>/fix.diff` - the fix (diffs > 200 kB are omitted) | `workspace/projects/<p>/intake/candidates.json` - mining cache |
| `intake/tasks/<id>/review.md` - review snapshot at approval | `workspace/projects/<p>/intake/github/` - GitHub API cache |
| `intake/tasks/<id>/llm/` - model calls (description, leakage check) | |
| `intake/surveys/<project>-<date>.json` - verdict of every candidate | |
| `intake/validation/*.json` - phase validation evidence | `workspace/projects/<p>/intake/explore/<task>/` - environment-check logs |
| `intake/scans/<project>-<revision>.json` - exploratory scan findings | |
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
| F3 | GitHub issue/PR/changelog retrieval, model-based description + leakage check | done |
| F4 | end-to-end runs on intake tasks (anyio, httpcore) | done |
| F5 | web UI wizard over `asr.intake.service` | done |
| F6 | exploratory mode (scan, findings, confirmed/unconfirmed outcomes, scanner recall) | done |
