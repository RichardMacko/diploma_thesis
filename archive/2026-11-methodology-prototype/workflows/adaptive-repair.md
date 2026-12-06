# Adaptive Repair Workflow

This is a decision guide, not a fixed pipeline. The agent may revisit earlier work, combine activities, or stop when evidence and task scope justify it. Do not create a stage merely to conform to this page.

## Decision loop

1. **Frame the task.** Identify the requested behavior, repository/revision, permissions, benchmark track, acceptance evidence, and information boundary. Surface ambiguity that changes correctness or evaluation.
2. **Build a useful repository model.** Inspect repository instructions, status, structure, relevant source/tests, dependencies, and permitted Git history. Choose depth based on task complexity; avoid broad context dumps without a reason.
3. **Establish an environment when needed.** Use [`../skills/environment-setup/SKILL.md`](../skills/environment-setup/SKILL.md) or `/setup` when dependencies or a reliable initial baseline are missing. For a new repository prepared for an experiment, first use onboarding. Select setup based on project evidence; skip or defer it when an adequate environment already exists or setup is unsafe/unnecessary.
4. **State the evidence and uncertainty.** Separate observations from hypotheses. Identify what evidence would distinguish likely explanations and what is not observable.
5. **Choose the next useful activity.** Consider targeted inspection, reproduction, test generation, static analysis, coverage, mutation analysis, history inspection, or direct repair. Select only what can answer a relevant question. Give a brief rationale for material inclusions/omissions. No arbitrary thresholds or required activity order.
6. **Update the plan from results.** If evidence contradicts a hypothesis, revise it. If a command fails, diagnose environment/tool issues before treating it as defect evidence. Avoid repeating an unchanged failed action without a reason.
7. **Repair when authorized and sufficiently grounded.** Prefer the smallest change supported by evidence. Keep tests and implementation changes distinguishable where useful.
8. **Validate against the claim.** Run the most relevant checks available, then broader checks when their expected evidence justifies the cost. Use an independent oracle for benchmark evaluation after the agent work is frozen.
9. **Stop or continue deliberately.** Stop when requested scope is met and evidence is adequate, or when blocked by a documented constraint. If continuing, identify the unresolved question the next action addresses.
10. **Report and retain evidence.** Summarize decisions, changed files, exact checks/results, limitations, and status. Record a Strategy Memory experience when the attempt offers reusable evidence; later attempts must retrieve and assess it before claiming reuse/learning.

## Activity selection cues

These are prompts for judgment, not mandatory gates:

- Reproduction is useful when behavior can be exercised and a baseline can distinguish the reported defect from environment noise.
- Environment setup is useful when required runtimes/dependencies are unavailable or uncertain, or a reproducible initial baseline is needed. Use the dedicated setup procedure rather than duplicating setup instructions here.
- Test generation is useful when expected behavior can be derived from permitted evidence and current tests do not adequately capture it.
- Mutation analysis is useful when test sensitivity is a research question or likely to inform test work; omit it when cost/tool incompatibility outweighs its expected evidence.
- Git history is useful when allowed and likely to clarify intent or regression context; omit it when benchmark blinding prohibits relevant history.
- Strategy Memory is useful when an entry appears contextually comparable. Transfer similarity and important differences must be recorded.

## Evidence to carry forward

Maintain a compact record of task/revision, baseline, observed defect evidence, hypotheses/unknowns, selected activities and reasons, strategy memory considered, generated tests/patch, validation and outcome. Use the experiment template for study runs; ordinary repair tasks need not produce a full experimental report.

## Making adaptation observable in a study

For each material decision point, record a brief event before acting where practical:

- what task/repository evidence is currently available;
- the activity or plan selected, deferred, omitted, or continued;
- a concise evidence-linked rationale, uncertainty, and what result would inform the next decision;
- after the action, the result and whether the plan was retained, changed, reordered, narrowed, expanded, or stopped, with the reason.

For a memory-related decision, add the candidate experience ID, relevant match and mismatch, disposition (reused, adapted, rejected, or not used), and whether it changed the plan. If no suitable memory exists, record that when memory use is under study. Do not equate availability, retrieval, or strategy variation with successful adaptation. A justified decision to retain the current plan or reject a poor-fit memory is informative too.

Capture a concise decision record, not private chain-of-thought and not every routine tool call. Preserve event order and raw actions where available. If the record is incomplete or rationale is only supplied after the action, label it; do not infer a decision from the final patch alone.
