import textwrap

from asr.mutation import OPERATORS, changed_functions, generate_mutants

SRC = textwrap.dedent('''
    import asyncio
    from anyio import CancelScope
    from anyio.lowlevel import checkpoint_if_cancelled

    class Res:
        async def cleanup(self):
            with CancelScope(shield=True):
                await run_sync(self._tmp.cleanup)
            await checkpoint_if_cancelled()

        async def use(self, conn):
            try:
                await conn.send()
            except BaseException:
                conn.close()
                raise
            finally:
                self.pool.release(conn)

        async def wait(self, fut):
            try:
                return await asyncio.shield(fut)
            except asyncio.CancelledError:
                raise
            except:
                pass
''')


def ops(mutants):
    return sorted(m.operator for m in mutants)


def test_every_operator_finds_its_pattern():
    found = {m.operator for m in generate_mutants(SRC, "res.py")}
    assert found == set(OPERATORS), set(OPERATORS) - found


def test_mutants_compile_and_change_only_target_span():
    for m in generate_mutants(SRC, "res.py"):
        mutated = m.apply(SRC)
        compile(mutated, "res.py", "exec")
        assert mutated != SRC
        assert len(mutated.splitlines()) <= len(SRC.splitlines())


def test_remove_shield_and_checkpoint():
    ms = generate_mutants(SRC, "res.py", operators=["remove-shield", "drop-cancel-checkpoint"],
                          functions={"Res.cleanup"})
    assert ops(ms) == ["drop-cancel-checkpoint", "remove-shield"]
    shield = next(m for m in ms if m.operator == "remove-shield")
    assert "CancelScope(shield=False)" in shield.apply(SRC)


def test_asyncio_shield_unwrapped():
    ms = generate_mutants(SRC, "res.py", operators=["remove-shield"], functions={"Res.wait"})
    assert len(ms) == 1 and "return await fut" in ms[0].apply(SRC)


def test_function_scope_filters():
    ms = generate_mutants(SRC, "res.py", functions={"Res.use"})
    assert {m.function for m in ms} == {"Res.use"}
    assert set(ops(ms)) == {"delete-finally-body", "narrow-base-exception", "swallow-cancellation", "drop-cleanup-call"}


def test_bare_except_narrowed():
    ms = generate_mutants(SRC, "res.py", operators=["narrow-base-exception"], functions={"Res.wait"})
    assert any("except Exception:" in m.apply(SRC) for m in ms)


def test_changed_functions():
    new = SRC.replace("await conn.send()", "await conn.send(1)")
    assert changed_functions(SRC, new) == {"Res.use"}


def test_unicode_columns():
    src = 'async def f(x):\n    s = "žluťoučký"; await checkpoint()\n'
    (m,) = generate_mutants(src, "u.py", operators=["drop-cancel-checkpoint"])
    assert m.apply(src) == 'async def f(x):\n    s = "žluťoučký"; pass\n'
