# Research Design

## Scope

Study an LLM agent's context-sensitive choices during software repair: what repository evidence it gathers, which analysis and test activities it selects, how it constructs and validates repairs, and whether recorded experience changes later decisions or outcomes. The framework is model- and host-independent. Host, model, provider, serving stack, tools, and configuration are recorded as experimental conditions because they can affect results.

This repository currently specifies procedures; it does not execute them. A human or agent host must provide the target checkout, tools, permissions, and experiment controls.

## Working terminology

- **Task:** a bounded defect or behavioral requirement with a repository revision and an independently checkable outcome.
- **Attempt:** one agent session on one task under one recorded condition.
- **Strategy:** the contextual plan chosen for an attempt, including activities selected, deferred, or omitted and the evidence/rationale for those choices.
- **Workflow:** a flexible decision process, not a mandatory fixed sequence.
- **Skill:** a reusable focused procedure for an activity such as repository analysis or test generation.
- **Strategy Memory:** persisted records of prior attempts and their context, decisions, evidence, and outcomes. It is not a guaranteed recipe or learned model.
- **Adaptivity:** evidence-grounded selection or revision of an agent's strategy in response to task/repository context, observed results, or relevant prior experience. Adaptivity is a process property; a different strategy is not by itself evidence of adaptation, and adaptation is not by itself evidence of benefit.
- **Strategy decision point:** a consequential choice of activity, order, scope, continuation, stopping, or memory use, recorded with the evidence available at that time.
- **Strategy adjustment:** a retain/change/reorder/stop decision made after new evidence, with the evidence and rationale that connect the result to the decision.
- **Transfer decision:** assessment of an experience from a distinct prior task for reuse, adaptation, rejection, or non-use in the current context.
- **Transfer utilization:** the prior experience demonstrably informs a current decision or action. Retrieval or a transfer decision alone is not utilization; beneficial transfer is a further outcome, not assumed.
- **Independent oracle:** tests or acceptance checks not authored solely by the evaluated agent and not exposed to it before its work is complete.
- **Generated test detection:** a generated test fails on the buggy baseline for the intended behavior. This alone does not prove that the test is valid or correctly specified.

Use these terms consistently in records and reports. Avoid conflating a passing project suite with independent repair correctness, or a mutation score with overall test quality.

## Research questions to refine

1. To what extent are activity choices and strategy adjustments supported by task/repository context and observed evidence?
2. When does experience retrieved from another task change a strategy, and is that transfer judged appropriate for the new context?
3. Under matched conditions, does access to a defined Strategy Memory corpus change decision quality or outcomes compared with no memory?

These are candidate questions, not established hypotheses. Narrow them and define outcomes before confirmatory runs.

## Measurement principles

Report task-level outcomes and denominators, not only aggregate scores. At minimum keep separate:

- **Repair correctness:** independent acceptance tests pass on the patched checkout; record partial/failed/blocked cases and regressions.
- **Test contribution:** a generated test detects the target bug on the buggy baseline, and whether it passes after repair. Review invalid, brittle, or overfitted tests separately.
- **Decision evidence:** chosen and omitted activities, rationale, and evidence gathered. Do not treat a plausible explanation as proof that the decision was effective.
- **Adaptivity:** evidence-supported selection, evidence-responsive adjustment, and cross-task transfer as operationalized below. Report trace coverage and reviewer judgments separately from outcomes.
- **Mutation evidence (optional):** tool and version, scope, mutants, killed/surviving/timed-out/equivalent counts where available. Mutation score is diagnostic, not a substitute for repair correctness.
- **Efficiency:** elapsed time, attempts, tool calls, and token/cost data when observable. State missing or estimated data.
- **Change quality:** patch/test scope and maintainability assessed with a declared rubric or independent review, not an unexplained subjective score.

### Operational evidence for adaptivity

Treat adaptivity as three observable, related dimensions. An attempt may show evidence for one dimension and not another.

1. **Context-sensitive selection:** at a consequential decision point, the agent identifies relevant task/repository evidence and selects, defers, or omits an activity in a way that independent reviewers judge supported by that evidence. Record the decision point, evidence visible before the choice, the choice, concise rationale, and expected information or result. Same-strategy choices can be adaptive when context supports them; different choices can be arbitrary.
2. **Evidence-responsive adjustment:** after an observed result, the agent retains, changes, reorders, narrows, expands, or stops work in a way that responds to that result. Record the prior plan, new evidence, update (including a justified decision not to change), and next action/expected observation. Unexplained changes and failure to respond to material contradictory evidence count against evidence of adaptation.
3. **Cross-task transfer decisions and utilization:** the agent assesses a prior experience's mechanism and transfer conditions, then reuses, adapts, rejects, or does not use it for stated reasons. Record the experience ID, source/target repository and task relation, relevant similarities/differences, disposition, and whether it affected a current decision. Rejection can evidence selective memory judgment, but is not itself transfer utilization. Retrieval alone is exposure; copying an action is not necessarily useful transfer.

For study runs, capture a concise decision trace at material decision points before the next action where practical. It should contain only observable context, candidate activity or decision, concise rationale, uncertainty/expected evidence, and subsequent result. Do not require private chain-of-thought. Keep timestamps/order or an equivalent event sequence so post-hoc explanations can be distinguished from contemporaneous reasons. Ordinary repair need not log every minor tool call.

Use a coding guide fixed before outcome review. Independent reviewers, preferably blind to repair outcome and condition where feasible, assess each trace event using categories such as **evidence-supported**, **unsupported**, or **not assessable** for selection, and **warranted**, **unwarranted**, or **not assessable** for an adjustment/transfer. Define these categories with examples for the study. Report event counts and proportions with their denominators, missing trace coverage, and reviewer agreement; do not collapse them into an unvalidated adaptivity score. Have reviewers assess only information available at that point to reduce hindsight bias.

Candidate indicators (report separately):

- eligible decision points with a recorded context and rationale;
- selected/deferred/omitted activities judged evidence-supported, by activity and decision type;
- material new evidence followed by a documented retain/change/reorder/stop decision, and the proportion judged warranted;
- unexplained strategy changes and missed responses to evidence that reviewers judged material;
- memory records retrieved, assessed, reused/adapted/rejected/not used, and the subset judged contextually appropriate; separately record whether a record changed a decision;
- cross-task and cross-repository transfer opportunities, transfer decisions, and actual utilization, with judged appropriate, neutral, harmful, or unassessable outcomes.

These are process indicators, not correctness or benefit metrics. Define the denominator for each indicator before coding: for example, a transfer-decision rate needs an explicit set of transfer opportunities, not just the retrieved records. For transfer coding, define in advance what makes a disposition context-appropriate; classify an outcome as neutral when no clear benefit or harm is evidenced, harmful when it leads to an unsupported choice or displaces relevant evidence, and unassessable when the trace is insufficient. More events or more frequent strategy changes do not imply greater adaptivity. Compare process indicators with repair correctness, test contribution, and efficiency as separate outcomes.

### Evaluating whether adaptation is useful

Descriptive trace review can show that a decision was evidence-linked, but cannot establish that adaptation caused better outcomes. For causal claims, use matched or randomized conditions that vary a defined adaptation support while holding task package, model/host, tools, permissions, prompts, and resource limits constant as far as possible. For Strategy Memory, compare a frozen, identified memory corpus with a no-memory condition on eligible tasks; use fresh runs, prevent test-task/reference-fix leakage into the corpus, and record actual retrieval and disposition. Pair process evidence with task-level repair, test, regression, and efficiency outcomes. A memory-enabled condition that retrieves nothing tests access/configuration, not successful utilization.

Where useful, compare decisions across preselected tasks that differ in a relevant context feature, or use a justified constrained-strategy ablation. Do not assume a fixed workflow is a valid control without specifying what it controls for. Report whether the agent made supported decisions and whether outcomes changed; neither alone proves the other. A single-task feasibility pilot can validate trace collection and coding, but cannot establish causal usefulness, transferability, or a general adaptivity effect.

Do not invent a composite score unless its components, weights, and interpretation are justified and fixed before analysis. Report per-task outcomes and uncertainty; a tiny pilot supports feasibility observations only.

## Design constraints

- Match task revision, task wording, model/host settings, tool access, time/token limits, and evaluation procedure across compared conditions as far as possible.
- For stochastic models, predeclare repeat count or a reasoned pilot design, preserve run identifiers/seeds where available, and report variability. Do not select only favorable attempts.
- Establish a baseline in a clean environment and preserve exact commands, exit codes, relevant logs, dependency/runtime versions, and known failures.
- Keep the independent oracle hidden during agent work and run it after agent outputs are frozen. Document any leakage, contamination, or evaluator dependence.
- Treat task selection and exclusions as part of the method. Record why each candidate was included/excluded before observing agent outcomes where feasible.
- Preserve raw records and patches; derive summaries from them. Do not rewrite failed attempts into success narratives.

## Limitations and threats to adaptivity claims

- **Stochasticity:** the same context may produce different decisions across runs. Repetition and matched conditions help characterize variability; a strategy difference alone cannot distinguish useful adaptation from sampling noise.
- **Task/context confounding:** tasks differ in difficulty, available evidence, repository conventions, and toolability. A strategy difference across unrelated tasks does not isolate a context response. Predefine task relations or compare tasks with a justified shared feature.
- **Incomplete or post-hoc traces:** agents may omit their actual decision process or provide plausible rationales after acting. Timestamp decision records where feasible, retain tool/action logs, and label incomplete evidence; traces remain self-reports.
- **Judgment and hindsight:** there is often no unique optimal strategy. Define coding examples in advance, use independent reviewers, assess truncated records before seeing outcomes when feasible, and report disagreement rather than forcing consensus.
- **Memory confounding:** memory corpus quality, size, retrieval method, wording, and accidental task leakage can affect results. Freeze corpus/version and exposure per condition; distinguish retrieval, consideration, use, and useful transfer.
- **Other condition changes:** model versions, prompts, host tools, context limits, repository checkout, permissions, budget, environment, and run order can mimic or mask adaptation. Record and match them, and state residual differences.
- **Outcome ambiguity:** successful repairs do not prove that choices were adaptive; a well-supported adaptive choice can still fail. Test flakiness, incomplete oracles, and environment failures can obscure usefulness. Keep process coding and outcome evaluation separate.
- **Public task exposure:** model training or prior benchmark exposure may imitate transfer. Record known exposure risks; do not claim a source of knowledge that cannot be identified.
- **Small samples and selection:** a pilot or selected successful runs cannot support broad conclusions. Report all attempts, exclusions, denominators, and task-level uncertainty.

## Assumptions requiring confirmation

The intended evaluated unit is an LLM coding-agent attempt on a repository-level task; the thesis will evaluate Strategy Memory and adaptive activity choice; and a controlled Python benchmark is feasible. These are provisional.

Before confirmatory experiments, decide how a **material decision point** is identified, which task/context features define transfer opportunities, how reviewers are trained and disagreements reported, and which intervention supports each causal claim. A rubric should specify the evidence needed for a decision to be considered supported without prescribing a single strategy. See `experiments/README.md` for pre-run requirements.
