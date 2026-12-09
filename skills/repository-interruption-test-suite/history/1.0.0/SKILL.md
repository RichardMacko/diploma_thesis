---
name: repository-interruption-test-suite
version: 1.0.0
description: Given a whole repository (no bug report), find its async components, build a deterministic interruption-safety test battery that does not duplicate the existing tests, run it component by component, stop at every proven bug to show the human the failing test and a verified fix proposal, and continue after the human decides.
stages: [exploration]
priority: 10
applies_when:
  frameworks: [asyncio, anyio, trio]
---
# Interruption-safety test battery for a whole repository

You get a repository and nothing else: no bug report, no failing test. Your job is to answer
one question as honestly as possible:

> **Does this code keep its promises when it is cancelled, times out, or is interrupted by an
> exception - and if not, where exactly, proven by a test?**

You work in an isolated sandbox with the repository checked out and its test dependencies
installed. You may read any file, write new test files and run tests. You never change or
delete existing tests. You change production code **only** when the human approves a fix at
a checkpoint (Step 8).

You work interactively. The human does not wait for a final report: as soon as you have
proven a bug, you stop, show it, propose a fix, and wait for the decision. Then you go on.

The result:
1. **The battery** - new test files that stay in the repository's style and can be run again.
2. **The decisions** - for every finding: the failing test, the proof, the fix proposal and what
   the human decided.
3. **The report** - what was checked, what held, and what is left.

A passing battery means "no defect found under these scenarios", never "the code is correct".
Say so in the report.

## How the work is ordered

Steps 1-3 are done once for the whole repository. Steps 4-8 are a loop over the components,
**highest risk first**: plan, write and run the tests of one component, judge the failures,
hold a checkpoint for every finding, then move to the next component. This way the most
likely bugs reach the human early, not at the end.

There is no fixed number of tests. You are done when every component of the map has every
applicable cell (technique × invariant, Step 4) either covered by a test - existing or new -
or skipped with a stated reason. If the run has to end earlier (time or budget), the report
lists exactly which components and cells were not examined.

## Step 1 - Map the async components

Search the production code (not the tests) for places where interruption can break something.
Useful search terms: `timeout`, `deadline`, `fail_after`, `move_on_after`, `wait_for`,
`CancelScope`, `shield`, `cancel`, `Lock`, `Semaphore`, `CapacityLimiter`, `Condition`, `Event`,
`Queue`, `pool`, `acquire`, `release`, `aclose`, `__aexit__`, `__aenter__`, `finally`,
`except BaseException`, `except CancelledError`, `get_cancelled_exc_class`, `TaskGroup`,
`create_task`, `start_soon`, `Future`, `waiter`, `_waiters`, `stream`, `connect`.

For each component write down (this is the **component map**, it goes into the report):
- **What it holds** - a lock, a slot, a connection, a file, a task, a waiter entry, a counter.
- **Where it is acquired and where released** - file and line.
- **Await points between acquire and release** - every one is a place where cancellation can
  arrive. Name them.
- **Cleanup path** - `finally`, `__aexit__`, `aclose`, callbacks. Does cleanup itself await?
  Is it shielded? Can it be cancelled half-way?
- **Waiters** - does it keep a queue of waiting tasks? What happens to a waiter that is
  cancelled right after it was chosen / notified / given the resource?
- **Public API** - how a user of the library reaches this code. Tests go through this API.

Then rank the components by risk. Higher risk:
- state changed before an await and restored only after it, without `finally`;
- cleanup that awaits (it can itself be cancelled);
- hand-off between tasks (notify, put/get, acquire on behalf of a waiter);
- shields, manual flags (`_closed`, `_owner`, counters), and `except` clauses that catch
  cancellation;
- code paths shared by several backends but implemented separately per backend.

Skip pure synchronous helpers, logging, and code without awaits.

## Step 2 - Read what is already tested

For each component in the map, find its existing tests (search the test directory for the
component's public names). Build a **coverage table**: component × interruption technique ×
invariant, marking which cells the existing tests already cover.

A new test is allowed only if it fills an empty cell or covers a code path (await point,
cleanup branch, waiter state) that no existing test reaches. Do not write a test that
differs from an existing one only in names or values. When a cell is covered, write
"covered by `tests/...::test_x`" in the report instead of a new test.

## Step 3 - Use the experience

Read `knowledge/experience.md` if it is provided. Entries are lessons approved by a human
from earlier runs. Decide yourself which apply to this repository; in the report list the
entries you **used** (and for what) and the ones you **ignored** (and why).

Experience changes **priority**, not truth: if an entry says "the lost wake-up after cancel
was a real bug in a Condition-like component", move every Condition/Event/Queue-like component
of this repository up the ranking and make sure the cancelled-after-signal technique is in its
plan. An entry never counts as evidence that a test failure is valid.

## Step 4 - Plan the tests of one component

Choose the techniques that fit the component. The catalogue is in
`deterministic-interruption-injection/strategies.toml`; summary:

| Technique | Use when |
|---|---|
| `pre-cancelled-scope` | entering / acquiring / cleaning up while already cancelled |
| `cancel-at-await-point` | a specific await between acquire and release |
| `timeout-expiry` | the component has its own timeout or deadline parameter |
| `exception-injection` | a callback, stream or inner operation can raise |
| `early-close` | close / aclose / `__aexit__` while an operation is in progress |
| `cancelled-after-signal` | a waiter is cancelled after it was notified or handed the resource (lost wake-up / lost item) |
| `cancel-during-cleanup` | cleanup awaits; cancel or time out while it runs |

`cancel-at-await-point` applies once per await point from the map, not once per component.

Every test asserts the base invariants that apply (catalogue in
`invariant-test-generation/invariants.toml`):
- `resource-released` - lock not held, slot / connection returned, file removed, waiter
  entry gone;
- `cancellation-propagated` - the caller sees the cancellation, it is not swallowed;
- `state-consistent` - the object can be used again or clearly reports itself closed;
- `original-exception-preserved` - cleanup errors do not mask the original error;
- `no-hang` - the scenario finishes; other waiters still make progress.

Write the plan of the component (technique, await point, invariant, why) before writing code;
it goes into the report.

## Step 5 - Write the tests

Rules from `invariant-test-generation` and `deterministic-interruption-injection` apply. In
addition:
1. Put the battery into new files `tests/test_interruption_<component>.py` (or the
   repository's test directory and naming). Never edit existing test files.
2. Go only through the public API. If a scenario cannot be reached without private attributes,
   say so in a comment and in the report; such a failure needs stronger proof (Step 7).
3. Deterministic only: interrupt with cancel scopes, events, checkpoints and controlled
   ordering - never with `sleep(<number>)` races. A test that depends on timing is invalid.
4. Run on every backend the repository supports (e.g. the anyio `anyio_backend` fixture with
   asyncio and trio), exactly as its own tests do.
5. One scenario per test; the name says the scenario; each assertion message names the
   invariant (`assert not lock.locked(), "resource-released: lock still held after cancel"`).
6. Each file starts with a short docstring: which component, which experience entries
   motivated it, and the run that created it. Later runs update this battery instead of
   writing a new one from scratch.

## Step 6 - Run

1. Run the new tests together with the existing tests of the same component, so you notice if
   your files break the suite (fixtures, plugins, import side effects).
2. Use the repository's timeout mechanism (pytest-timeout) for `no-hang`; a hang is a result,
   not a reason to delete the test.
3. Run every failing test **three times** on every backend. Record the counts.

## Step 7 - Decide whether a failure is a real bug

A false finding is worse than a missed one. A failing test becomes a **finding** only if every
check below passes; otherwise it is either a **test error** (fix or drop the test and say so)
or an **open question** (report it, but not as a bug, and do not stop for it).

1. **Stable** - fails 3 of 3 runs. Flaky means test error until proven otherwise.
2. **Right reason** - the failure is the invariant assertion (or the `no-hang` timeout), not
   an import error, a fixture error, a typo, or an exception from the test's own setup.
3. **Contract** - the violated behaviour is promised: by documentation, a docstring, the type
   or name of the API, the project's own tests of a neighbouring case, or the documented
   behaviour of the standard-library equivalent (`asyncio.Lock`, `asyncio.Condition`, ...).
   Quote the source. If you cannot find one, it is an open question.
4. **Differential evidence** (when available) - the same test passes on another backend, on a
   sibling component, or with the interruption removed. A failure on one backend only is
   strong evidence; a failure everywhere needs a stronger contract argument.
5. **Mechanism** - point to the production lines that cause it and explain the sequence:
   which await is interrupted, what state is left behind, why cleanup does not restore it.
   If you cannot explain the mechanism, it is an open question.
6. **Minimal** - remove everything from the test that is not needed to fail. The minimal test
   is the one you show.
7. **Fix check** - write the smallest fix that follows from the mechanism (patterns in
   `interruption-safety-repair-patterns`) and try it on a **temporary copy** of the code
   (`git stash` / a scratch worktree), never in the working tree the human sees. The fix must
   make the failing test pass on every backend and must not make any existing test or other
   battery test fail. Then remove it again. If no small fix works, the finding still stands
   when checks 1-6 pass, but say that the fix is unknown.

Never make a test fail by asserting something the code never promised, and never make a test
pass by weakening its assertion. If you change a test after it failed, say what and why.

## Step 8 - Checkpoint: show the finding and wait

As soon as a failure passes Step 7, stop the loop and present it to the human. Do not
collect findings for later. Show, in this order and briefly:

1. **Where** - component, file:line of the defect.
2. **The test** - the minimal failing test (file::name) and its failure output, with counts
   per backend (e.g. `asyncio 3/3 fail, trio 0/3 fail`).
3. **Why it is a bug** - the contract quote and the mechanism in two to five sentences.
4. **The fix** - propose it as an edit to the production file, so the human sees the current
   code next to the changed code (in Claude Code the edit approval shows this diff), with one
   sentence on why it is the smallest correct fix and the result of the fix check.

Then wait for the human's answer and act on it:

| Answer | What you do |
|---|---|
| **apply** | Keep the edit. Run the component's existing tests and its battery again on every backend; report the result in one line. The failing test stays in the battery as a regression test. |
| **reject fix** | Do not change the code. The finding stays a finding; record that the fix was rejected and the human's reason if given. Continue on the unchanged code. |
| **not a bug** | Do not change the code. Record the human's reason, mark the test as discarded (move it out of the battery or delete it), and treat the reason as a lesson for the report. |
| **later** | Do not change the code. Keep the test, mark the finding as pending, continue. |

After the answer, continue with the next cell of the same component, then the next component.
Never apply a fix without an explicit **apply**.

## Step 9 - Report

At the end write `report.md` with these sections:
1. **Scope** - repository, revision, backends, what was not examined and why.
2. **Component map** - from Step 1, with risk ranking.
3. **Coverage** - the table from Step 2: existing tests, new tests, skipped cells with reasons.
4. **Experience** - entries used (for what) and ignored (why).
5. **Results** - per new test: pass / fail (counts per backend).
6. **Findings and decisions** - per finding: title, minimal test, contract quote, mechanism with
   file:line, differential evidence, failure counts, the proposed fix (diff) and the human's
   decision; for applied fixes the result of the re-run.
7. **Open questions and discarded tests** - with the reason.
8. **Lessons** - at most four short observations useful for later runs on other repositories
   (which component type or technique found something, which was a dead end, what the human
   called "not a bug" and why). Also write them in the form the run's brief asks for; the human
   reviews them and decides whether any of them goes into the experience.

## Do not
- Do not change production code except by an edit the human approved with **apply**.
- Do not change existing tests, configuration or dependencies.
- Do not use the network, and do not search git history, issues or changelogs for known fixes:
  the battery must find problems from the code itself (this keeps measurements on historical
  revisions honest).
- Do not stop for, or report as a bug, a failure that fails any check in Step 7.
- Do not claim the repository is correct because the battery passed.
