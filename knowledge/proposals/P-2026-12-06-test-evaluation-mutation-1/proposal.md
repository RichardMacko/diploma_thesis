---
id: P-2026-12-06-test-evaluation-mutation-1
skill: test-evaluation-mutation
from_version: 1.0.0
to_version: 1.1.0
lessons: [demo-anyio-2-L1, ablation-anyio-noskills-1-L1]
runs: [ablation-anyio-noskills-1, demo-anyio-2]
status: proposed
created: 2026-12-06T13:18:50+00:00
---
# Proposal P-2026-12-06-test-evaluation-mutation-1

Add cancellation-assertion pitfalls (later checkpoints and enclosing scopes mask propagation; assert the raise directly on the call), a masking check in survivor analysis, and map propagation survivors to assert-cancellation-propagated.

Review `diff.patch`, edit `SKILL.md.new` if needed, then run `asr skills apply P-2026-12-06-test-evaluation-mutation-1`.
