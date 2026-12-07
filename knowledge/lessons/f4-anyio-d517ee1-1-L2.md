---
id: f4-anyio-d517ee1-1-L2
run: f4-anyio-d517ee1-1
task: anyio-d517ee1
skill: test-evaluation-mutation
skill_version: 1.0.0
kind: failure
code: refinement-rejected
stage: improvement
confidence: observed
source: improvement
recurrence: 1
created: 2026-12-07T21:17:52+00:00
status: open
---
# Proposed test refinement was rejected

## Confidence: observed

A fact in the run's own records; the cause is not established by it.

## Evidence

- does not pass reliably on repaired code: ['fail', 'fail', 'fail']

## Candidate generalisation

Refinements must keep bug detection and existing kills.

Lessons must be generalised before they enter a skill: never copy task-specific facts (file names, the reference fix) into skill text.
