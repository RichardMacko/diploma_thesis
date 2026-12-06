# Hidden evaluation oracle

Ground truth per task: the historical fix revision and the upstream tests added by it.
Only `asr.evaluation` reads this directory, and only after the agent phase has finished.
Nothing here is ever placed in a prompt, a sandbox, or an agent-visible file.

To run blind experiments with a tool-using agent later, move this directory outside the
agent's reach and point `ASR_ORACLE_DIR` at it.
