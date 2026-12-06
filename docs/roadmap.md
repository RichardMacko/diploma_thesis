# Six-month roadmap (Dec 2026 - May 2027)

| Month | Milestone | Deliverables / exit criteria |
|---|---|---|
| 1 (Dec) | **MVP hardened** | Demo task stable over 5 repeated runs; 4 more anyio/redis-py tasks configured (development split); service containers (Redis, Postgres) in the executor (`services` in task.toml, per-run network); per-run cost/time budget; CI for the framework tests |
| 2 (Jan) | **Benchmark** | 15-20 verified tasks across anyio, redis-py, httpcore, psycopg (+ asyncpg/aiohttp candidates); fixed development / held-out split (>= 2 projects held out entirely); oracle sanity check automated (`asr verify-task`); additional operators: move-cleanup-across-await, weaken-cleanup-exception-handling, remove-uncancel / cancel-scope-misuse; equivalent-mutant triage protocol |
| 3 (Feb) | **Baselines** | (1) standard agent: Claude Code with tools inside the sandbox, no skills, same budget; (2) framework without improvement loop; (3) framework without skills; (4) existing human tests (pre-fix suite) as reference; repeated runs (n >= 3) per configuration; statistics plan |
| 4 (Mar) | **Skill evolution study** | Lessons from development tasks -> proposals -> applied versions (v1.x); held-out comparison v1.0 vs v1.x; human review of every proposal recorded; anti-contamination checks (no task-specific text in skills) |
| 5 (Apr) | **Human comparison + test-quality study** | Small study: tests written by developers vs framework vs standard agent on 3-5 tasks; mutation score on upstream fixes, detection, flakiness, review effort; UI for experiment comparison and skill management (diffs between versions) |
| 6 (May) | **Thesis** | Final experiments frozen (framework commit + skill versions + model ids); results tables generated from `run.json`; threats to validity (model non-determinism, contamination of training data, operator coverage, equivalent mutants); replication package (Docker images, tasks, oracle, shadow repos) |

Open risks: model training-data contamination for public fixes (mitigate with held-out recent
fixes after the model cutoff and with semantic rather than textual comparison); service-backed
tasks (Redis/Postgres) increase runtime and flakiness; equivalent mutants inflate "survived".
