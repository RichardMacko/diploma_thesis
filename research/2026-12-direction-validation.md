# Research direction validation (Nov-Dec 2026)

**Decision:** Adaptive AI-driven testing and repair of *interruption-safety bugs* in Python
asynchronous libraries (cancellation, timeouts, exceptions, early close, disconnect).

## Why this direction
- Path-traversal and DB-atomicity directions were evaluated and rejected (weak originality, existing
  tooling, few reproducible tasks with tests).
- Closest prior work: AegisAsync (arXiv 2610.18831) - static detection only (6 detectors), no test
  generation, no repair. flake8-async/ruff ASYNC102/103/104/120 - lint rules. General mutation tools
  (mutmut, cosmic-ray) have no async/finally/shield/cancellation operators (cosmic-ray's
  `exception_replacer` is the only related one; mutmut's True/False swap hits `shield=True` only incidentally).
- Related: SWE-Exp (experience memory), Meta ACH (mutation-guided test generation), swallowed-error studies.

## Verified task pool (fail on parent, pass on fix; deterministic unless noted)
| Project | Fix commits | Environment |
|---|---|---|
| anyio | f6a15f6 (MVP task), 46b9422, 031412d, 633965b | Docker py3.12, no services |
| redis-py | 30bd3cf, be1af1d, 5a3cb83, 8f99fd3, d9fede6 | Redis container; run only added tests |
| httpcore | 31a4a56, 7b04cda | Docker py3.12 (fails on 3.14 for unrelated typing reasons) |
| psycopg | bf06859d, d35091e2, 534e0cba | Postgres container; compat editable install; b2b9a36f hangs on buggy (needs timeouts) |

Candidates not yet verified: psycopg 9d082f08, 95b9c2d7; asyncpg 4cf0220, c06bcb4, fdc6bc8;
aiohttp dea24897, 9df7b2bc; aiokafka e3701a6 and starlette 5a10fba (fix without tests);
redis CVE-2023-28858 -> 28859.

## Mutation pilot
- anyio f6a15f6: remove-shield and drop-cancel-checkpoint both killed by the upstream test and both
  *survive* the pre-fix test-suite.
- redis-py 30bd3cf: delete-finally-cleanup, narrow-BaseException, drop-cancel-branch-cleanup,
  swallow-cancellation, drop-mark-broken - all killed by the fix's tests.

## Methodological consequences
- Development vs held-out split: the v1.0.0 skills were written with knowledge of the anyio and
  redis-py pilots; held-out evaluation must use the other projects.
- Blind mode: the agent never sees the fix revision; mutation-guided improvement runs on the
  agent's own repair; ground truth enters only in the hidden evaluation after the run.
