# Adaptive Software Repair Framework

Research and operational foundation for **AI-Driven Automated Software Repair: Adaptive Processes for Test Generation and Code Repair**.

The framework guides a tool-capable LLM agent through repository understanding, defect investigation, test generation, repair, and evidence collection. The agent chooses which activities to use and in what order from task evidence. The framework supplies decision principles and reusable procedures; it does not implement an orchestrator or promise autonomous execution.

## What is here

- [`AGENT_GUIDE.md`](AGENT_GUIDE.md): short entry point for an agent working in a target repository.
- [`workflows/adaptive-repair.md`](workflows/adaptive-repair.md): adaptive decision process and stop conditions.
- [`skills/`](skills/): focused procedures for repository analysis, test generation, mutation analysis, repair, and evidence/memory.
- [`strategy-memory/`](strategy-memory/): inspectable JSONL experience format and example.
- [`experiments/`](experiments/): evaluation rationale, protocols, and recording template.
- [`docs/research-design.md`](docs/research-design.md): scope, terminology, research questions, measures, and design constraints.
- [`archive/draft-before-redesign-2026-11-27.zip`](archive/draft-before-redesign-2026-11-27.zip): recoverable snapshot of the initial draft.

## Capability status

**Implemented here:** documentation, decision procedures, experiment templates, and example data only. **Not implemented:** repair orchestration, benchmark checkout/isolation, memory retrieval, metric computation, automatic test execution, model adapters, or MCP servers. These capabilities require separate implementation and validation before they can be claimed.

## Suggested first study

Begin with one memory-disabled feasibility attempt on an eligible BugsInPy task, after checking that its environment and hidden-oracle boundary are workable. This validates the protocol only; a memory-effect study requires a separate seed-memory design and matched multi-task comparison. See [`experiments/README.md`](experiments/README.md). Do not start until the pilot task, leakage controls, baseline, independent oracle, and run plan are recorded.

## Design rule

Prefer contextual agent judgment over fixed strategy thresholds. Record the evidence behind important choices and outcomes so later experiments can test whether the agent adapts usefully. Add deterministic software only to address a demonstrated reliability or measurement gap.
