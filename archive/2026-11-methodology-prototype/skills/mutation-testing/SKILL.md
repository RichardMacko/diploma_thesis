---
name: mutation-testing
description: Decide when mutation analysis can inform Python repository repair and guide a safe, evidence-grounded run with Cosmic Ray.
---
# Mutation Analysis

Mutation testing deliberately makes small changes to production code and checks whether tests detect them. It measures test sensitivity to a defined set of changes; it is not a defect finder, proof of correctness, or substitute for an independent acceptance oracle.

## Decide whether to run

Use mutation testing when a concrete question about test sensitivity can affect the next repository-analysis or repair decision. Useful evidence includes a focused production target with behavioral expectations, a reproducible test command, and a passing baseline, while coverage or existing tests leave uncertainty about whether important behavior is asserted. It can also assess whether a newly proposed regression test detects a specific behavior change, provided that test is evaluated separately from repair acceptance.

Defer or skip it when the test baseline is failing or unstable, tests cannot run reliably in the required environment, the target cannot be isolated to a meaningful scope, the run cost is disproportionate to the expected information, or results will not influence a decision. Diagnose setup and infrastructure problems rather than interpreting them as mutation results. A passing baseline is a precondition for meaningful interpretation, not evidence that the repository has no defects.

Before running, state the question, expected useful evidence, and the decision it could inform. Select the smallest production module/package that represents the relevant behavior and is exercised by the available tests. Avoid tests, generated code, vendored code, and unrelated modules through scope selection or explicit exclusions. Record why the scope and exclusions fit the question; a larger mutant count is not inherently better.

## Select and run a tool

Inspect repository instructions, Python version, dependency manager, lockfiles, test command, current environment, existing mutation configuration/session, and worktree state. Prefer an established compatible tool if one is already configured. For the initial Python workflow, use Cosmic Ray when its compatibility and configuration fit the repository; consult [`references/cosmic-ray.md`](references/cosmic-ray.md) for installation, configuration, session initialization, execution, reporting, and troubleshooting. The reference is also the version-aware procedure for checking command syntax and options before use. Do not install a tool or alter project dependency declarations when the expected evidence does not justify it.

Keep mutation analysis distinct from repair. Do not change source or tests to improve a score during the run. Preserve the pre-run test baseline and worktree state; check for existing configuration/session files before writing, and do not overwrite them without explicit authorization. In controlled experiments, follow the applicable experiment protocol and information boundary; never run hidden acceptance tests or expose evaluator-only evidence.

## Record and interpret

Record repository revision and pre/post status; Python/runtime and Cosmic Ray versions; environment/install strategy; exact test and Cosmic Ray commands; configuration and target/exclusions; baseline outcome; session/report locations; and execution outcome. Preserve relevant raw output. Report counts/statuses available from the tool, including completed, killed, surviving, timed-out, invalid, errored, or pending jobs as distinct categories. Do not silently discard incomplete or infrastructure-failed jobs.

A killed mutant indicates that some test behavior distinguished that mutation from the original; it does not establish test validity or correctness. A survivor means the configured tests did not distinguish that mutant under this run. Inspect promising survivors against intended behavior and the changed expression, then decide whether to generate a focused test, investigate a possible defect/ambiguous requirement, narrow an unsuitable scope, or stop. Do not automatically add tests: equivalent or behaviorally irrelevant mutations, unreachable code, weak assertions, and environment/test-command errors can all explain survivors. Timeouts are ambiguous until distinguished from hangs, resource limits, and genuine behavioral divergence.

Treat mutation score as a diagnostic summary only. It depends on target scope, operators, exclusions, test command, tool version, and run completion; it is neither overall test quality nor repair correctness. Keep mutation findings separate from independent acceptance-test outcomes and report limitations or unassessed mutants explicitly.
