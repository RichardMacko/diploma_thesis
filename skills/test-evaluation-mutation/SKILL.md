---
name: test-evaluation-mutation
version: 1.0.0
description: Judge a generated test by real execution - bug detection, stability, and kills of interruption-safety mutants - and turn surviving mutants into concrete test improvements.
stages: [improvement]
priority: 10
applies_when:
  frameworks: [asyncio, anyio, trio]
---
# Test evaluation and mutation testing

Passing on fixed code and failing on buggy code is necessary but not sufficient: a test can
detect the reported bug yet miss closely related regressions. Domain mutants make the gap
visible. Interpret results by category - never merge them into one number:

| Signal | Meaning |
|---|---|
| bug detection | fails on the buggy revision, passes on the repaired one |
| stability | identical outcome over repeated runs (otherwise: flaky - not evidence) |
| mutant killed | the test fails when a specific interruption-safety mechanism is removed |
| mutant survived | the test does not check the property that mechanism protects |
| mutant invalid | the mutant broke import/collection - says nothing about the test |
| claimed equivalent | argued to be behaviourally identical; a claim, not a proof |

## Operators and the property each one probes
- `remove-shield` - cleanup must complete even when cancelled while it runs
- `drop-cancel-checkpoint` - a pending cancellation must still reach the caller
- `delete-finally-body`, `drop-cleanup-call` - the resource must be released
- `narrow-base-exception` - handling must also run for cancellation (BaseException)
- `swallow-cancellation` - cancellation must propagate

## Analysing a survivor
1. Read the mutant diff and the property it violates.
2. Decide whether the mutant is reachable from the scenario the bug report describes. If the
   mutated code is only reachable in a different scenario, a *new* test function may be needed.
3. If you believe the mutant is equivalent, say so explicitly with the reason; it will be
   recorded as a claim, not counted as killed.
4. Otherwise choose an improvement strategy from `improvement-strategies.toml` and change the
   test so it asserts the missing property. Keep all assertions that already detect the bug.
