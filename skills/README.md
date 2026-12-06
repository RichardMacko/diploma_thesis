# Skills

Domain-specific, versioned instructions the framework gives to the model at specific stages.
Each skill directory contains:

| File | Purpose |
|---|---|
| `SKILL.md` | Frontmatter (`name`, `version`, `description`, `stages`, `applies_when`, `priority`) and the instructions |
| `CHANGELOG.md` | Every version, with the experiment and lesson that motivated the change |
| `*.toml` | Structured data the engine reads (strategy catalogue, invariants, improvement map, patterns) |
| `history/<version>/` | Snapshots of earlier versions (written by `asr skills apply`) so old versions stay runnable |

Skills are selected per stage by `asr.skills.registry.SkillRegistry.select` from repository and
bug-report features; the selection and its reasons are stored in every run record together with
the version and SHA-256 of each skill. Change skills only through `asr skills propose/apply`
(or by hand with a version bump and a CHANGELOG entry) so experiments stay comparable.
