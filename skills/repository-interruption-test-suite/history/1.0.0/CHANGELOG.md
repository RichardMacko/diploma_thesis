# Changelog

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
