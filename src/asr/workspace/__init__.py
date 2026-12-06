"""Repository isolation: Research Workspace + Shadow Repository.

* ``mirror``  - a bare mirror of the upstream repository (read-only input, never modified)
* ``sandbox`` - a history-free snapshot of one revision; the only code the agent touches
* ``shadow``  - a per-project Git repository with experiment artifacts (tests, patches, logs, results)
"""
from asr.workspace.mirror import Mirror, ensure_mirror
from asr.workspace.sandbox import Sandbox, create_sandbox
from asr.workspace.shadow import ShadowRepo

__all__ = ["Mirror", "ensure_mirror", "Sandbox", "create_sandbox", "ShadowRepo"]
