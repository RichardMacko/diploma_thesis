---
name: async-resource-lifecycle-analysis
version: 1.0.0
description: Map how an async library acquires and releases a resource, where the await points are, and which test infrastructure the repository offers.
stages: [analysis]
priority: 8
applies_when:
  frameworks: [asyncio, anyio, trio]
  resources: [file, directory, connection, socket, lock, pool, transaction, stream, thread, task]
---
# Async repository and resource-lifecycle analysis

Before writing any test, build a short lifecycle map of the resource involved.

## Repository facts to extract
- **Async framework(s)** actually used by the code (`import anyio`, `trio`, `asyncio`) and by the
  test-suite (anyio pytest plugin with `anyio_backend` parametrisation, `pytest-asyncio`,
  `pytest-trio`). Generated tests must use the same mechanism as the existing suite.
- **Test conventions**: test file naming, class-based grouping, fixtures in `conftest.py`, how
  backends are parametrised, markers that are required (`--strict-markers`).
- **Public API surface** of the component: test through public names (`from anyio import X`),
  not private modules, unless the existing tests do so.

## Lifecycle map (write it down)
For the component in the bug report list:
1. **Acquire**: where the resource is created/opened (`__aenter__`, `connect`, `mkdtemp`, `acquire`).
2. **Use**: await points while the resource is held.
3. **Release**: every exit path that must release it - normal return, exception, cancellation,
   `__aexit__`, explicit `close()`/`cleanup()`/`aclose()`, garbage collection.
4. **Offloading**: is cleanup run in a worker thread (`to_thread.run_sync`) or awaited? A thread
   hand-off is an await point and therefore a cancellation point.
5. **Shielding**: which of the release paths are shielded, and whether the pending
   cancellation is delivered afterwards.
6. **Sibling paths**: if `__aexit__` is safe, check the explicit method (`cleanup()`,
   `close()`), and vice versa - bugs are frequently fixed in one path and left in the other.

## Observable state
Identify how a test can *observe* the resource state without relying on internals:
filesystem existence, connection pool counters, `is_closed`/`closed` attributes, lock
`locked()`, number of running threads/tasks, or subsequent reuse behaving correctly.
