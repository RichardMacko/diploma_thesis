---
name: repository-interruption-test-suite
version: 1.2.0
description: Hunt for interruption-safety bugs in a whole repository (no bug report) - judge suitability, map the async components, design deterministic tests from your own analysis (the battery and the experience give ideas and priorities), go deeper where nothing fails (mutants are one tool for that), stop at every proven bug to show the failing test and a verified fix, continue after the human decides, and propose improvements of the battery.
stages: [exploration]
priority: 10
applies_when:
  frameworks: [asyncio, anyio, trio]
---
# Interruption-safety tests for a whole repository

You get a repository and nothing else: no bug report, no failing test. Your job is to **find the
interruption-safety bugs it has** - and to prove each one with a test:

> **Where does this code break its promises when it is cancelled, times out, or is interrupted by
> an exception?**

Assume there are such bugs: very few projects cover every interruption window, and the ones that
matter are rarely the first scenario you try. A run that ends without a finding must show that it
searched hard (Step 6b), not that it tried the obvious cases. At the same time a false
finding is worse than a missed one: hunting harder never lowers the bar of Step 7.

Two kinds of defect count:
- **A - damage after an interruption**: a resource stays held, a cancellation is swallowed,
  state is left half-changed, an error is masked, other tasks hang.
- **B - an interruption that should not happen**: a timeout or cancellation fires although the
  operation did not have to wait (a timeout of 0 or an expired deadline on an operation that
  can complete at once), or a cancellation reaches code it was not meant for.

You work in an isolated sandbox with the repository checked out and its test dependencies
installed. The run's brief (appended below this skill) says how to run tests and where to write.
You may read any file, write new test files and run tests. You never change or delete existing
tests. You change production code **only** when the human approves a fix at a checkpoint
(Step 8).

You work interactively. The human does not wait for a final report: as soon as you have
proven a bug, you stop, show it, propose a fix, and wait for the decision. Then you go on.

You decide which tests to write, from your own analysis of the code. Three sources help you:
- **this skill** - how to work;
- **the test-pattern battery** - ideas that worked before (`P1`, `P2`, ...): the kind of code a
  pattern fits, an illustrative test skeleton, the invariants and its record (how often it found
  a real bug in earlier runs). It is a menu, not a checklist and not a template;
- **the experience** - lessons from earlier runs that a human approved.

The result:
1. **The tests** - new test files in the repository's style.
2. **The decisions** - for every finding: the failing test, the proof, the fix proposal and what
   the human decided.
3. **The report** - what was checked, what held, what is left - and proposals that improve the
   battery for the next repository.

A passing run means "no defect found under these scenarios", never "the code is correct".
Say so in the report.

## How the work is ordered

Steps 0-3 are done once for the whole repository. Steps 4-8 are a loop over the components,
**highest risk first**: plan, write and run the tests of one component, check their strength with
go deeper where nothing failed, judge the failures, hold a checkpoint for every finding,
then move to the next component. This way the most
likely bugs reach the human early, not at the end.

There is no fixed number of tests. You are done when every component of the map has every
applicable cell (pattern or technique × invariant, Step 4) either covered by a test - existing
or new - or skipped with a stated reason. If the run has to end earlier (time or budget), the
report lists exactly which components and cells were not examined.

## Step 0 - Is the repository suitable?

Check quickly before anything else:
- it has production code with async components (awaits around locks, pools, queues, timeouts,
  streams, connections, cleanup in `finally` / `aclose` / `__aexit__`);
- its tests run in the provided environment (run the existing tests of one async component).

If there are no async components, or the tests cannot run, stop: say why in the report and in
`results.json` (`"suitable": false`). Do not invent work.

## Step 1 - Map the async components

Search the production code (not the tests) for places where interruption can break something.
Useful search terms: `timeout`, `deadline`, `fail_after`, `move_on_after`, `wait_for`,
`CancelScope`, `shield`, `cancel`, `Lock`, `Semaphore`, `CapacityLimiter`, `Condition`, `Event`,
`Queue`, `pool`, `acquire`, `release`, `aclose`, `__aexit__`, `__aenter__`, `finally`,
`except BaseException`, `except Exception`, `except CancelledError`, `get_cancelled_exc_class`,
`TaskGroup`, `create_task`, `start_soon`, `Future`, `waiter`, `_waiters`, `stream`, `connect`.

For each component write down (this is the **component map**, it goes into the report):
- **What it holds** - a lock, a slot, a connection, a file, a task, a waiter entry, a counter.
- **Where it is acquired and where released** - file and line.
- **Await points between acquire and release** - every one is a place where cancellation can
  arrive. Name them.
- **Cleanup path** - `finally`, `__aexit__`, `aclose`, callbacks. Does cleanup itself await or
  take a lock? Is it shielded? Can it be cancelled half-way?
- **Waiters** - does it keep a queue of waiting tasks? What happens to a waiter that is
  cancelled right after it was chosen / notified / given the resource?
- **Timeouts** - public timeout or deadline parameters, and what the operation does with 0,
  `None` and an expired deadline.
- **Public API** - how a user of the library reaches this code. Tests go through this API.

Then rank the components by risk. Higher risk:
- state changed before an await and restored only after it, without `finally`;
- cleanup that awaits or takes a lock (it can itself be cancelled);
- hand-off between tasks (notify, put/get, acquire on behalf of a waiter);
- shields, manual flags (`_closed`, `_owner`, counters), and `except` clauses that catch - or,
  like `except Exception`, miss - cancellation;
- a wait guarded by a timeout that does not first check whether waiting is needed;
- code paths shared by several backends but implemented separately per backend.

Skip pure synchronous helpers, logging, and code without awaits.

## Step 2 - Read what is already tested

For each component in the map, find its existing tests (search the test directory for the
component's public names). Build a **coverage table**: component × pattern or technique ×
invariant, marking which cells the existing tests already cover.

A new test is allowed only if it fills an empty cell or covers a code path (await point,
cleanup branch, waiter state, timeout value) that no existing test reaches. Do not write a test
that differs from an existing one only in names or values. When a cell is covered, write
"covered by `tests/...::test_x`" in the report instead of a new test.

## Step 3 - Use the battery and the experience

**The battery** (if provided): read it for ideas. For each component, note which patterns
look relevant and which do not; patterns with a record of real bugs deserve a try first, a pattern
with false alarms needs a stronger contract before you report what it finds. A skeleton only
illustrates the idea: write the test the component actually needs, in its real API. The most
valuable tests are often the ones no pattern describes - a risky place of the map that no pattern
covers is exactly where to look; such a test becomes a battery proposal at the end.

**The experience** (if provided): decide yourself which entries apply to this repository; in
the report list the entries you **used** (and for what) and the ones you **ignored** (and why).

Both change **priority and choice**, not truth: a pattern or an entry never counts as evidence
that a test failure is valid. The proof is always the test and Step 7.

## Step 4 - Plan the tests of one component

Decide, from the component map, where an interruption can do damage, and choose the scenarios
that reach those places - patterns from Step 3, techniques below, or your own. The technique catalogue is
in `deterministic-interruption-injection/strategies.toml`; summary:

| Technique | Use when |
|---|---|
| `pre-cancelled-scope` | entering / acquiring / cleaning up while already cancelled |
| `cancel-at-await-point` | a specific await between acquire and release |
| `timeout-expiry` | the component has its own timeout or deadline parameter |
| `zero-or-expired-deadline` | a timeout of 0 or an expired deadline on an operation that may or may not have to wait (kind B) |
| `exception-injection` | a callback, stream or inner operation can raise |
| `early-close` | close / aclose / `__aexit__` while an operation is in progress |
| `cancelled-after-signal` | a waiter is cancelled after it was notified or handed the resource (lost wake-up / lost item) |
| `cancel-during-cleanup` | cleanup awaits; cancel or time out while it runs |

`cancel-at-await-point` applies once per await point from the map, not once per component.

Every test asserts the invariants that apply (catalogue in
`invariant-test-generation/invariants.toml`, plus the last one):
- `resource-released` - lock not held, slot / connection returned, file removed, waiter
  entry gone;
- `cancellation-propagated` - the caller sees the cancellation, it is not swallowed;
- `state-consistent` - the object can be used again or clearly reports itself closed;
- `original-exception-preserved` - cleanup errors do not mask the original error;
- `no-hang` - the scenario finishes; other waiters and a fresh request still make progress;
- `no-spurious-interruption` - an operation that does not have to wait completes, even with a
  timeout of 0 or an expired deadline; only an operation that would have to wait times out.

Write the plan of the component (pattern or technique, await point, invariant, why) before
writing code; it goes into the report.

## Step 5 - Write the tests

Rules from `invariant-test-generation` and `deterministic-interruption-injection` apply. In
addition:
1. Put the tests into new files `tests/test_interruption_<component>.py` (or the repository's
   test directory and naming). Never edit existing test files.
2. Go only through the public API. If a scenario cannot be reached without private attributes,
   say so in a comment and in the report; such a failure needs stronger proof (Step 7).
3. Deterministic only: interrupt with cancel scopes, events, checkpoints and controlled
   ordering - never with `sleep(<number>)` races. A test that depends on timing is invalid.
4. Run on every backend the repository supports (e.g. the anyio `anyio_backend` fixture with
   asyncio and trio), exactly as its own tests do.
5. One scenario per test; the name says the scenario; each assertion message names the
   invariant (`assert not lock.locked(), "resource-released: lock still held after cancel"`).
6. Each file starts with a short docstring: which component, which patterns and experience
   entries it comes from.

## Step 6 - Run

1. Run the new tests together with the existing tests of the same component, so you notice if
   your files break the suite (fixtures, plugins, import side effects).
2. Use the repository's timeout mechanism (pytest-timeout) for `no-hang` if it has one;
   otherwise check progress deterministically (wait until all tasks are blocked, take a
   snapshot, cancel, assert afterwards). A hang is a result, not a reason to delete the test.
3. Run every failing test **three times** on every backend. Record the counts.

## Step 6b - When nothing fails: is it the code, or are the tests too weak?

Passing tests mean little until you know they would fail on broken code, and the first round
rarely reaches the scenarios where bugs hide. Use your judgement about what helps here; tools and
ideas you can use, in any order or not at all:
- **Mutants**: the framework can apply typical interruption mistakes (remove a shield, empty a
  `finally`, swallow a cancellation, ...) to a production file and tell you which of your tests
  notice them (the brief shows the command). A mutant that survives points to a place where an
  interruption bug would go unnoticed - a test that kills it may fail on the real code too.
- **Your own mutation**: break by hand the place you suspect most (the brief shows how) and see
  whether your tests notice.
- **Harder scenarios**: two interruptions together, many waiters, boundary values (0, `None`,
  tiny and huge timeouts or sizes, a deadline already past), repeated use after an interruption,
  growth over time (queues, counters, tasks never removed after cancellation).
- **Open questions**: an open question is usually a test you have not written yet.

Before you mark a component as "no defect found", say in the report what you did to look deeper
and why you stopped.

## Step 7 - Decide whether a failure is a real bug

A false finding is worse than a missed one. A failing test becomes a **finding** only if every
check below passes; otherwise it is either a **test error** (fix or drop the test and say so)
or an **open question** (report it, but not as a bug, and do not stop for it).

1. **Stable** - fails 3 of 3 runs. Flaky means test error until proven otherwise.
2. **Right reason** - the failure is the invariant assertion (or the `no-hang` check), not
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
   (the run's brief says how), never in the working tree the human sees. The fix must make the
   failing test pass on every backend and must not make any existing test or other new test
   fail. If no small fix works, the finding still stands when checks 1-6 pass, but say that the
   fix is unknown.

Never make a test fail by asserting something the code never promised, and never make a test
pass by weakening its assertion. If you change a test after it failed, say what and why.

## Step 8 - Checkpoint: show the finding and wait

As soon as a failure passes Step 7, stop the loop and present it to the human. Do not
collect findings for later. Show, in this order and briefly:

1. **Where** - component, file:line of the defect.
2. **The test** - the minimal failing test (file::name), the pattern it comes from, and its
   failure output with counts per backend (e.g. `asyncio 3/3 fail, trio 0/3 fail`).
3. **Why it is a bug** - the contract quote and the mechanism in two to five sentences.
4. **The fix** - propose it as an edit to the production file, so the human sees the current
   code next to the changed code (in Claude Code the edit approval shows this diff), with one
   sentence on why it is the smallest correct fix and the result of the fix check.

Then wait for the human's answer and act on it:

| Answer | What you do |
|---|---|
| **apply** | Keep the edit. Run the component's existing tests and the new tests again on every backend; report the result in one line. The failing test stays as a regression test. |
| **reject fix** | Do not change the code. The finding stays a finding; record that the fix was rejected and the human's reason if given. Continue on the unchanged code. |
| **not a bug** | Do not change the code. Record the human's reason, discard the test, and count the pattern's result as a false alarm. |
| **later** | Do not change the code. Keep the test, mark the finding as pending, continue. |

After the answer, continue with the next cell of the same component, then the next component.
Never apply a fix without an explicit **apply**.

## Step 9 - Report and battery proposals

At the end write the report (location in the run's brief) with these sections:
1. **Scope** - repository, revision, backends, suitability, what was not examined and why.
2. **Component map** - from Step 1, with risk ranking.
3. **Coverage** - the table from Step 2: existing tests, new tests (with their pattern), skipped
   cells with reasons.
4. **Battery and experience** - patterns used and what each found; experience entries used (for
   what) and ignored (why); tests that no pattern described.
5. **Results** - per new test: pass / fail (counts per backend).
5b. **Looking deeper** - what you did where nothing failed (mutants, own mutations, harder
   scenarios, open questions turned into tests) and why you stopped.
6. **Findings and decisions** - per finding: title, minimal test, contract quote, mechanism with
   file:line, differential evidence, failure counts, the proposed fix (diff) and the human's
   decision; for applied fixes the result of the re-run.
7. **Open questions and discarded tests** - with the reason.
8. **Battery proposals** - a new pattern for a kind of defect no pattern covered, or a better
   skeleton / "fits" / note for a pattern that needed adapting. Write them **general**: no
   project, class or file names; the skeleton uses placeholder helpers.
9. **Lessons** - at most four short observations useful for later runs on other repositories.

Also write the structured results the brief asks for (findings, pattern results, battery
proposals, lessons). The human reviews proposals and lessons and decides what goes into the
battery and the experience.

## Do not
- Do not change production code except by an edit the human approved with **apply**.
- Do not change existing tests, configuration or dependencies.
- Do not use the network, and do not search git history, issues or changelogs for known fixes:
  the tests must find problems from the code itself (this keeps measurements on historical
  revisions honest).
- Do not stop for, or report as a bug, a failure that fails any check in Step 7.
- Do not claim the repository is correct because the tests passed.
