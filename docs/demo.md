# Demo scenario: anyio `TemporaryDirectory.cleanup()` under cancellation

**Bug** (anyio, upstream revision `623a480`, fixed upstream in `f6a15f6` / #1316): when
`TemporaryDirectory.cleanup()` is awaited in an already-cancelled scope, the worker-thread
cleanup is aborted at its first checkpoint and the directory is left on disk. A complete fix must
also *still deliver* the pending cancellation to the caller - the agent is not told this.

**Provenance of this task:** it was prepared by hand before `asr intake` existed. The bug report
was written with knowledge of the fix and `source_hints` name the file the fix changed
(`hints_policy = "oracle-files"`: localisation is given to the agent). `asr task create anyio
--commit f6a15f6` re-derives the same oracle automatically (task `anyio-623a480`, see
`docs/intake.md`).

## Run it

```bash
asr prepare anyio-tempdir-cleanup-cancel      # once: mirror + Docker image (~15 s)
asr run anyio-tempdir-cleanup-cancel          # ~5-7 min, ~$0.30 with Sonnet via Claude Code
asr web                                       # or start it from the UI: http://127.0.0.1:8765
```

In the UI: **Experiments -> New experiment** -> task, provider *Claude Code*, model `sonnet` ->
*Start*. The run page shows the pipeline stages and the live event log; when finished, the tabs
show Outcome, Analysis & strategy (candidates, choice, rejected alternatives, skills per stage),
Tests (all versions), Mutation loop (history and mutant table), Repair & regression (diff),
Hidden evaluation (agent test vs reference tests on upstream-fix mutants), Records (provenance,
LLM calls with prompts, artifacts, all test executions).
To re-execute deterministically choose provider *Replay recorded run*.

## What happened in the recorded runs (2026-12-06)

| Run | Configuration | Time | LLM | Test v0 on buggy | Repair | Mutants of repair (v0 -> final) | Hidden evaluation |
|---|---|---|---|---|---|---|---|
| `demo-anyio-1` | full | 280 s | 5 calls, $0.34 | fails (assertion), 1st attempt | 1st attempt | 5/5 -> no refinement needed | detects bug; 3/3 upstream mutants; reference test passes on repair |
| `demo-anyio-2` | full | 416 s | 6 calls, $0.29, Sonnet 5.5 | fails (assertion, exception), 1st attempt | 1st attempt, identical to upstream fix | **4/5 -> 5/5** (drop-cancel-checkpoint survived; refinement accepted) | detects bug; 3/3; reference test passes |
| `ablation-anyio-noskills-1` | without `invariant-test-generation` and `deterministic-interruption-injection` | 331 s | 6 calls, $0.27 | fails, 1st attempt (free-form strategy) | 1st attempt | **4/5 -> 5/5** (same survivor, refinement accepted) | detects bug; 3/3; reference test passes |
| replay of `demo-anyio-2` (started from the UI) | recorded LLM responses | 275 s | replay | identical | identical | identical | identical |

`demo-anyio-1` has two recording defects fixed afterwards (model attributed to the auxiliary
Haiku call; full-file patch due to CRLF snapshot) - see the shadow repo note.

### The interesting step: mutation-guided improvement in `demo-anyio-2`

The first test included a "propagation" check that called `await checkpoint()` *after*
`cleanup()`. Mutant M05 (remove `await checkpoint_if_cancelled()` from the repaired `cleanup()`)
survived. The model's survivor analysis:

> The existing propagation test misses it because it calls `await checkpoint()` right after
> cleanup(). That checkpoint raises the cancellation itself, whether or not cleanup() did. [...]
> The fix is to call cleanup() under `pytest.raises(get_cancelled_exc_class())` inside the
> cancelled scope.

The refined test was re-validated (fails 3/3 on the buggy baseline, passes 3/3 on the repair,
kills M01-M05) and accepted. The hidden evaluation then confirmed the final test kills all three
interruption-safety mutants of the **upstream** fix, as the reference upstream test does.

### Level C on real evidence

```
asr lessons demo-anyio-2                      # -> knowledge/lessons/demo-anyio-2-L1.md
asr lessons ablation-anyio-noskills-1         # -> knowledge/lessons/ablation-anyio-noskills-1-L1.md
asr skills propose --lesson demo-anyio-2-L1 --lesson ablation-anyio-noskills-1-L1
# -> knowledge/proposals/P-2026-12-06-test-evaluation-mutation-1 (v1.0.0 -> v1.1.0 draft, not applied)
asr skills apply P-2026-12-06-test-evaluation-mutation-1   # human decision; snapshots v1.0.0 under history/
```

The drafted revision adds a generalised section "Assertion pitfalls for cancellation properties"
(later checkpoints and enclosing scopes mask propagation). It is left unapplied for review.

## Honest reading of these results

- The task is in the **development split**: the v1.0.0 skills were written by the author with
  knowledge of this bug (the repair-patterns skill even shows the shield + checkpoint idiom).
  These runs demonstrate that the pipeline works end to end with real execution; they are **not**
  evidence of generalisation. That requires held-out tasks and repeated runs (see roadmap).
- The ablation still succeeded; with one task and one run per configuration nothing can be said
  about the effect of skills.
- Only three mutants of the upstream fix exist in scope (one function changed); the mutation score
  is coarse on such a small fix.
- Some test runs report pytest `error` outcomes in addition to failures (teardown errors in
  anyio's strict warning configuration when a directory leaks); they are recorded but not
  separately classified yet.
