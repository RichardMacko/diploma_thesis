"""ASR - adaptive AI-driven testing and repair of interruption-safety bugs.

Package layout (agent-facing code never imports :mod:`asr.evaluation`):

* :mod:`asr.workspace`  - upstream mirrors, agent sandboxes, shadow repositories
* :mod:`asr.execution`  - Docker / local executors and the pytest runner
* :mod:`asr.skills`     - versioned skill registry, selection and evolution
* :mod:`asr.llm`        - provider abstraction (Claude Code, Anthropic API, replay, scripted)
* :mod:`asr.agent`      - the agent stages (analysis, strategy, tests, repair, improvement)
* :mod:`asr.mutation`   - interruption-safety mutation operators and engine
* :mod:`asr.evaluation` - hidden oracle evaluation (runs after the agent finished)
* :mod:`asr.pipeline`   - orchestration of one experiment run
"""

__version__ = "0.1.0"
