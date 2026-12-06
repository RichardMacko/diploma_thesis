---
name: regression-validation-review
version: 1.0.0
description: Validate a repair against the existing test-suite with a baseline comparison, check stability, and review the patch for side effects before reporting.
stages: [review]
priority: 7
applies_when:
  frameworks: [asyncio, anyio, trio]
---
# Regression validation and repair review

## Validation protocol (executed by the framework)
1. Run the related existing tests on the **unmodified** sandbox (baseline) and on the repaired
   sandbox. A *regression* is a test that passes in the baseline and fails after the repair.
   Tests already failing in the baseline are reported separately, never blamed on the repair.
2. Run the generated test several times on both versions; any outcome change is flakiness and
   invalidates detection claims.
3. Record everything: commands, environment image, per-test outcomes.

## Review questions (answered by the model, stored in the report)
- Which invariant did the repair restore, and which code line restores it?
- Can the change alter behaviour on the non-interrupted path?
- Are there sibling code paths with the same defect that the repair did not touch?
- What remains unverified (other backends, Python versions, platforms)?
Report limitations honestly; "all tests pass" is not a proof of correctness.
