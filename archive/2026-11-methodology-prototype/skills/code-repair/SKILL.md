---
name: code-repair
description: Produce a focused, evidence-supported source repair and validate it against the task.
---
# Code Repair

1. Confirm the defect claim, expected behavior, edit authorization, baseline, and relevant user changes.
2. Consult relevant Strategy Memory records and assess transfer conditions, differences, and cautions.
3. Choose a repair approach that addresses the evidence while limiting unrelated changes. Use an established project tool or codemod where appropriate; do not add infrastructure for a one-off edit without justification.
4. Apply the change and inspect the complete diff. Keep generated tests and source changes identifiable when useful for evaluation.
5. Run focused tests first, then relevant regression, formatting, typing, or build checks when available and useful. Record exact commands and outcomes.
6. If validation fails, determine whether the cause is the repair, test, or environment before changing strategy. Do not repeat an unchanged attempt without new evidence.
7. Report what the evidence establishes and what remains unverified. Never claim success from an unrun check.
