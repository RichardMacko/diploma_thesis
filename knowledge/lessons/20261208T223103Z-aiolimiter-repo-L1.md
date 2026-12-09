---
id: 20261208T223103Z-aiolimiter-repo-L1
run: 20261208T223103Z-aiolimiter-repo
task: repo:aiolimiter
skill: repository-interruption-test-suite
skill_version: 1.1.0
kind: repository-check
code: repository:exploration:verify-the-project-installs-in-the-test-
stage: exploration
confidence: hypothesis
source: repository-run
recurrence: 1
created: 2026-12-08T22:37:29+00:00
status: open
stages: exploration
project: aiolimiter
---
# Verify the project installs in the test environment first

## Confidence: hypothesis

An inferred cause or the model's own claim. Confirm it (hidden evaluation, or the same finding in further runs) before it changes a skill; `asr skills propose` refuses it unless --allow-hypotheses is given.

## Evidence

- aiolimiter c6b3e78b9c87: hatchling/uv-dynamic-versioning 'Unable to detect version control system' -> collection-error

## Candidate generalisation

Run the existing tests of one component before any planning. Projects whose version comes from VCS metadata (dynamic-versioning build backends) fail to install in a container without a VCS binary or history; end the run at Step 0 with the cause, and do not patch build configuration to get around it.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
