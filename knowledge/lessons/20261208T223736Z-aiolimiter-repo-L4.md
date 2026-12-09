---
id: 20261208T223736Z-aiolimiter-repo-L4
run: 20261208T223736Z-aiolimiter-repo
task: repo:aiolimiter
skill: repository-interruption-test-suite
skill_version: 1.1.0
kind: battery-pattern
code: battery:waiter-cancelled-after-hand-off
stage: exploration
confidence: hypothesis
source: repository-run
recurrence: 1
created: 2026-12-08T22:43:27+00:00
status: open
stages: exploration
battery: P1
---
# Trigger the hand-off synchronously through a non-suspending public call

Improves battery pattern P1.

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- The limiter's only await point is the waiter future; the window after set_result and before resumption was reached only by a synchronous trigger, and a mutant dropping the pass-on callback made exactly this test fail.

## Candidate generalisation

- note: if the component exposes a call that runs its waker without suspending (e.g. a zero-amount acquire, a notify), use it to perform the hand-off and cancel the chosen waiter on the next line; for time-driven components mock the loop clock and advance it right before the trigger.

### Test skeleton

```python
async def test_waiter_cancelled_right_after_hand_off():
    component = make_full_component()
    with mocked_clock() as clock:
        a = start_waiter(component); await settle()
        b = start_waiter(component); await settle()
        clock.advance(enough_for_one())
        await component.non_suspending_trigger()   # hand-off to a, a not resumed
        a.cancel()                                  # no await in between
        await settle()
        snapshot = (a.cancelled(), b.done(), free_capacity(component))
        await cleanup([a, b])
    assert snapshot[1], "no-hang: capacity handed to the cancelled waiter was lost"
```

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
