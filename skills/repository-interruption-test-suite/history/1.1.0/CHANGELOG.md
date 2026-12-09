# Changelog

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
