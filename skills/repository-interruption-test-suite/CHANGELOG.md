# Changelog

## 1.2.0 - 2026-12-08
- Goal stated as hunting bugs: assume the repository has interruption-safety bugs; a run without a
  finding must show that it searched hard. The validity bar of Step 7 is unchanged.
- The model designs the tests from its own analysis; the battery is a menu of ideas with
  illustrative skeletons, not a checklist or template; tests no pattern describes are welcome and
  become battery proposals.
- New Step 6b: when nothing fails, look deeper - the model decides how: the framework's interruption
  mutants (`asr run-tests --mutate`, available in the same session), its own hand-made mutation,
  harder scenarios, open questions turned into tests. Tools and ideas, not mandatory steps; the
  report says what was done and why the model stopped.
- Motivation (author): run 20261208T223736Z-aiolimiter-repo ended after the first round of tests
  with no finding and two open questions left as notes; the model checked one test with a hand-made
  mutant on its own initiative.

## 1.1.0 - 2026-12-08
- Works with the new test-pattern battery (`knowledge/battery.md`): patterns are chosen per
  component (those with a record of real bugs first), concrete tests are built from their
  skeletons, results are reported per pattern, and the run ends with battery proposals.
- Step 0: judge whether the repository is suitable before mapping it.
- Second defect kind B, "an interruption that should not happen": technique
  `zero-or-expired-deadline`, invariant `no-spurious-interruption`, timeouts in the component map.
  Motivation: run 20261208T205728Z-httpcore-repo found five cancellation bugs but missed the known
  zero-timeout bug of task httpcore-bfe97bc, because the skill only covered damage after an
  interruption. That task was moved from held-out to development (decision of the author) before
  this change.
- `no-hang` without pytest-timeout: deterministic progress check; a fresh request must complete.
- Cleanup that takes a lock and `except Exception` (missing cancellation) raise the risk ranking.

## 1.0.0 - 2026-12-08
- First version: repository-wide interruption-safety battery (map components, check existing
  coverage, prioritise from the experience, then per component, highest risk first: plan,
  write deterministic tests, run 3x per backend, validity gate including a fix check on a
  temporary copy, checkpoint with the human - apply / reject fix / not a bug / later - and
  continue; final report).
- No fixed number of tests: the run ends when every applicable technique × invariant cell of
  every component is covered or skipped with a reason.
- New stage `exploration`; no existing pipeline stage selects it, so earlier experiments are
  unaffected.
