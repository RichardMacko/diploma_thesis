"""Regression tests for the P0 findings of run 20261206T220504Z-anyio-c237c32:

* the accepted test failed only because its own teardown closed a listener that a server task still
  used (ClosedResourceError inside an ExceptionGroup) - it failed on every fix as well;
* the analysis showed the model the wrong file (the first hint in alphabetical order) instead of the
  file that defines the API named in the bug title.

The failure text below mirrors the structure of that run's JUnit output with project-neutral names."""
import textwrap
from types import SimpleNamespace

from asr.agent.analysis import identifiers_in, rank_files, source_context
from asr.agent.validity import (Expectation, cleanup_lines, judge_failure, judge_failures, mentions_invariant,
                                predicted_exceptions, state_identifiers)
from asr.execution.pytest_runner import TestOutcome as Outcome
from asr.execution.pytest_runner import ASSERTION, EXCEPTION, TEST_ERROR, failure_details, parse_junit

TEST_PATH = "tests/test_asr_generated.py"

# test file whose teardown (finally) closes the listener before the server task group is done
TEARDOWN_TEST = textwrap.dedent('''\
    import pytest
    from mylib import connect, create_task_group, create_listener


    async def _exercise(driver):
        listener = await create_listener()
        try:
            async with create_task_group() as server_tg:
                server_tg.start_soon(listener.serve, handler)
                await driver(listener)
        finally:
            await listener.aclose()


    async def test_cancel_after_connect_closes_socket():
        await _exercise(driver)
''')   # line 8: "async with create_task_group() as server_tg:", line 16: "await _exercise(driver)"

GROUP_FAILURE = textwrap.dedent('''\
    + Exception Group Traceback (most recent call last):
      |   File "/work/tests/test_asr_generated.py", line 16, in test_cancel_after_connect_closes_socket
      |     await _exercise(driver)
      |   File "/work/tests/test_asr_generated.py", line 8, in _exercise
      |     async with create_task_group() as server_tg:
      |   File "/work/src/mylib/_backends/_asyncio.py", line 871, in __aexit__
      |     raise BaseExceptionGroup(
      | ExceptionGroup: unhandled errors in a TaskGroup (1 sub-exception)
      +-+---------------- 1 ----------------
        | Traceback (most recent call last):
        |   File "/work/src/mylib/abc/_sockets.py", line 282, in serve
        |     stream = await self.accept()
        |   File "/work/src/mylib/_backends/_asyncio.py", line 1701, in accept
        |     raise ClosedResourceError from None
        | mylib.ClosedResourceError
        +------------------------------------
''')

JUNIT = """<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" tests="2">
<testcase classname="tests.test_asr_generated" name="test_cancel_after_connect_closes_socket[asyncio]" time="0.1">
<failure message="ClosedResourceError() [single exception in ExceptionGroup]">{text}</failure></testcase>
<testcase classname="tests.test_asr_generated" name="test_cancel_after_connect_closes_socket[trio]" time="0.1">
<failure message="ClosedResourceError() [single exception in ExceptionGroup]">{text}</failure></testcase>
</testsuite></testsuites>"""

REPORT = ("connect_tcp() leaks the socket when the enclosing cancel scope is cancelled right after the "
          "connection is established. Expected: the socket is closed and the CancelledError propagates.")


def outcome(kind, text, message="", nodeid="tests/test_asr_generated.py::test_x"):
    types, frames = failure_details(text)
    return Outcome(nodeid, "failed", kind, message, 0.0, types, frames)


# -- extraction --------------------------------------------------------------------------------------------

def test_failure_details_reads_leaf_types_and_frames_of_exception_groups(tmp_path):
    p = tmp_path / "junit.xml"
    p.write_text(JUNIT.format(text=GROUP_FAILURE.replace("<", "&lt;").replace(">", "&gt;")))
    outcomes, _ = parse_junit(p)
    assert len(outcomes) == 2
    o = outcomes[0]
    assert o.kind == EXCEPTION
    assert set(o.exception_types) == {"ExceptionGroup", "ClosedResourceError"}
    assert "tests/test_asr_generated.py:16" in o.frames and "tests/test_asr_generated.py:8" in o.frames
    assert "src/mylib/abc/_sockets.py:282" in o.frames          # /work/ prefix stripped


def test_failure_details_keeps_the_order_of_mixed_traceback_styles():
    text = ('tests/test_asr_generated.py:5: in test_x\n    run()\n'
            '  File "/work/src/lib.py", line 3, in run\n'
            'tests/test_asr_generated.py:9: in helper\nE   KeyError: \'x\'\n')
    types, frames = failure_details(text)
    assert frames == ["tests/test_asr_generated.py:5", "src/lib.py:3", "tests/test_asr_generated.py:9"]
    assert types == ["KeyError"]


def test_failure_details_does_not_eat_the_pytest_E_marker():
    types, _ = failure_details("E   ExceptionGroup: errors (1 sub-exception)\nE   ValueError: bad\n")
    assert types == ["ExceptionGroup", "ValueError"]


# -- validity gate -----------------------------------------------------------------------------------------

def test_the_c237c32_teardown_failure_is_not_accepted_as_a_bug_reproduction():
    predicted = predicted_exceptions(REPORT, '{"consequences": ["socket closed", "CancelledError propagates"]}')
    assert "CancelledError" in predicted and "ClosedResourceError" not in predicted
    o = outcome(EXCEPTION, GROUP_FAILURE, "ClosedResourceError() [single exception in ExceptionGroup]")
    ok, bad = judge_failures([o, o], TEST_PATH, TEARDOWN_TEST, predicted)
    assert not ok and len(bad) == 2
    assert "ClosedResourceError" in bad[0] and "setup or teardown" in bad[0]


def test_assertion_failures_are_accepted():
    o = outcome(ASSERTION, "E   AssertionError: socket-closed: socket leaked\n", "AssertionError: socket leaked")
    assert judge_failures([o], TEST_PATH, TEARDOWN_TEST, set()) == (True, [])


def test_an_exception_predicted_by_the_report_is_accepted():
    text = ('  File "/work/tests/test_asr_generated.py", line 16, in test_x\n'
            '  File "/work/src/mylib/core.py", line 40, in run\nRuntimeError: lock released twice\n')
    o = outcome(EXCEPTION, text, "RuntimeError: lock released twice")
    predicted = predicted_exceptions("Calling run() twice raises RuntimeError")
    ok, why = judge_failure(o, TEST_PATH, cleanup_lines(TEARDOWN_TEST), predicted)
    assert ok and "RuntimeError" in why
    ok, why = judge_failure(o, TEST_PATH, cleanup_lines(TEARDOWN_TEST), set())
    assert not ok and "neither the bug report nor the analysis predicts" in why


def test_a_predicted_exception_escaping_from_the_tests_finally_block_is_rejected():
    # line 12 of TEARDOWN_TEST is "await listener.aclose()" inside finally
    assert cleanup_lines(TEARDOWN_TEST)[12] == "finally block"
    text = ('  File "/work/tests/test_asr_generated.py", line 16, in test_x\n'
            '  File "/work/tests/test_asr_generated.py", line 12, in _exercise\n'
            '  File "/work/src/mylib/core.py", line 7, in aclose\nRuntimeError: already closed\n')
    o = outcome(EXCEPTION, text, "RuntimeError: already closed")
    ok, why = judge_failure(o, TEST_PATH, cleanup_lines(TEARDOWN_TEST), {"RuntimeError"})
    assert not ok and "finally block" in why


# -- assertions: only an assertion that demonstrates an expected invariant is a bug signal -------------------

ASSERT_TEST = textwrap.dedent('''\
    import pytest
    from mylib import CancelledError, Pool


    @pytest.fixture
    def pool():
        p = Pool(2)
        assert p.available == 2, "fresh pool"
        yield p
        assert p.closed, "pool closed by fixture"


    class TestPool:
        def setup_method(self):
            self.events = []
            assert not self.events

        def test_cancel_releases(self, pool):
            started = pool.start()
            assert started, "precondition: job started"
            try:
                pool.cancel()
                assert pool.available == 2
                assert pool.available == 2, "resource-released: slot leaked after cancel"
                with pytest.raises(CancelledError):
                    pool.wait()
                pool.release_all()
            finally:
                assert not self.events, "no stray events"
                assert pool.available == 2, f"resource-released in cleanup ({pool.available})"
''')
INFORMED = Expectation(predicted=set(), invariants=["resource-released", "cancellation-propagated"],
                       state={"available"})


def line_of(snippet, src=ASSERT_TEST):
    return next(i for i, l in enumerate(src.splitlines(), 1) if snippet in l)


def failing_at(snippet, message="AssertionError: x"):
    text = (f'  File "/work/tests/test_asr_generated.py", line {line_of("def test_cancel_releases")}, in test_cancel_releases\n'
            f'  File "/work/tests/test_asr_generated.py", line {line_of(snippet)}, in f\n{message}\n')
    return outcome(ASSERTION, text, message)


def judge_at(snippet, expect=INFORMED, message="AssertionError: x"):
    return judge_failures([failing_at(snippet, message)], TEST_PATH, ASSERT_TEST, expect)


def test_assertions_in_setup_code_are_rejected():
    ok, bad = judge_at('"fresh pool"')
    assert not ok and "fixture-setup" in bad[0] and "precondition failed" in bad[0]
    ok, bad = judge_at("assert not self.events")
    assert not ok and "(line 16, setup)" in bad[0]


def test_assertions_labelled_as_preconditions_are_rejected():
    ok, bad = judge_at('"precondition: job started"')
    assert not ok and "labelled as a precondition" in bad[0]


def test_cleanup_and_fixture_teardown_assertions_need_a_named_invariant():
    ok, bad = judge_at('"no stray events"')
    assert not ok and "cleanup code" in bad[0] and "resource-released" in bad[0]
    ok, bad = judge_at('"pool closed by fixture"')
    assert not ok and "fixture teardown" in bad[0]
    assert judge_at('"resource-released in cleanup')[0]          # a cleanup check that IS the invariant


def test_body_assertions_need_an_invariant_or_the_observable_state():
    assert judge_at('"resource-released: slot leaked after cancel"')[0]
    # no message, but it inspects the observable state named by the analysis
    o = failing_at("assert pool.available == 2", "AssertionError: assert 1 == 2")
    assert judge_failure(o, TEST_PATH, {}, INFORMED, ASSERT_TEST)[0]
    # same assertion without any state information: names no invariant -> rejected with guidance
    only_invariants = Expectation(invariants=["resource-released"])
    ok, why = judge_failure(o, TEST_PATH, {}, only_invariants, ASSERT_TEST)
    assert not ok and "names none of the expected invariants" in why and "message that names it" in why


def test_did_not_raise_counts_when_the_expected_exception_relates_to_an_invariant():
    msg = "Failed: DID NOT RAISE <class 'mylib.CancelledError'>"
    assert judge_at("with pytest.raises(CancelledError):", message=msg)[0]
    ok, _ = judge_at("with pytest.raises(CancelledError):", Expectation(invariants=["resource-released"]), msg)
    assert not ok
    assert judge_at("with pytest.raises(CancelledError):", Expectation(predicted={"CancelledError"},
                                                                         invariants=["resource-released"]), msg)[0]


def test_assertion_raised_inside_the_code_under_test_is_accepted_from_the_body_only():
    assert judge_at("pool.release_all()")[0]
    text = (f'  File "/work/tests/test_asr_generated.py", line {line_of("yield p")}, in pool\n'
            'AssertionError: internal\n')
    ok, _ = judge_failures([outcome(ASSERTION, text, "AssertionError: internal")], TEST_PATH, ASSERT_TEST, INFORMED)
    assert not ok


def test_without_expectations_body_assertions_are_taken_at_face_value():
    assert judge_at("assert pool.available == 2", Expectation())[0]
    assert not judge_at('"no stray events"', Expectation())[0]
    assert not judge_at('"fresh pool"', Expectation())[0]


def test_invariant_matching():
    assert mentions_invariant("resource released: slot leaked", ["resource-released"]) == "resource-released"
    assert mentions_invariant("socket closed after cancel", ["the socket is closed when cancelled"])
    assert mentions_invariant("socket still open", ["the socket is closed when cancelled"]) is None
    assert state_identifiers("pool.available, the `_closed` flag and bytes_sent, but not plain prose") == \
        {"available", "_closed", "bytes_sent"}
    e = Expectation({"ValueError"}, ["resource-released"], {"available"})
    assert Expectation.from_dict(e.to_dict()) == e


def test_errors_in_the_test_itself_and_passing_tests():
    bad = outcome(TEST_ERROR, "E   NameError: name 'x' is not defined\n", "NameError: name 'x' is not defined")
    assert not judge_failure(bad, TEST_PATH, {}, set())[0]
    passed = Outcome("tests/test_asr_generated.py::test_ok", "passed")
    assert judge_failures([passed], TEST_PATH, "", set()) == (True, [])


def test_exception_groups_alone_are_not_a_prediction():
    assert predicted_exceptions("raises an ExceptionGroup with a ValueError") == {"ValueError"}


# -- localisation ------------------------------------------------------------------------------------------

def test_bare_call_identifiers_are_extracted():
    ids = identifiers_in("connect_tcp() leaks the socket when cancelled")
    assert "connect_tcp" in ids


def test_the_file_defining_the_title_api_ranks_first_regardless_of_hint_order():
    hints = ["src/mylib/_core/_eventloop.py", "src/mylib/_core/_sockets.py", "src/mylib/_core/_tasks.py"]
    idx = {"connect_tcp": [("src/mylib/_core/_sockets.py", 120)],
           "sleep": [("src/mylib/_core/_eventloop.py", 40)],
           "CancelScope": [("src/mylib/_core/_tasks.py", 10)]}
    mentioned = ["connect_tcp", "sleep", "CancelScope"]
    ranked, why = rank_files("connect_tcp() leaks the socket when cancelled", mentioned, idx, hints, [])
    assert ranked[0] == "src/mylib/_core/_sockets.py"
    assert any("named in the title" in r for r in why[ranked[0]])
    # without title evidence the hint order is kept (stable tie-break)
    ranked, _ = rank_files("Resource leak on cancellation", [], idx, hints, [])
    assert ranked == hints


def test_title_api_outside_the_hints_is_still_found():
    idx = {"open_file": [("src/mylib/_core/_fileio.py", 5)]}
    ranked, _ = rank_files("open_file() leaks the handle", ["open_file"], idx, ["src/mylib/_core/_tasks.py"], [])
    assert ranked[0] == "src/mylib/_core/_fileio.py"


class _FakeSandbox:
    def __init__(self, files):
        self.files = files

    def exists(self, rel):
        return rel in self.files

    def read(self, rel):
        return self.files[rel]


def test_source_context_shows_several_files_within_the_budget():
    files = {"a.py": "def helper():\n    return 1\n" + "x = 1\n" * 50,
             "b.py": "async def connect_tcp(host):\n    return host\n",
             "c.py": "def unrelated():\n    pass\n"}
    ctx = SimpleNamespace(sandbox=_FakeSandbox(files))
    text = source_context(ctx, ["b.py", "a.py", "c.py", "missing.py"], ["connect_tcp", "helper"])
    assert "### `b.py`" in text and "async def connect_tcp" in text and "### `a.py`" in text
    assert "c.py" not in text            # no named definition and not the first file -> omitted
    full = source_context(ctx, ["a.py", "b.py"], [], full=True, budget=60)
    assert "(truncated)" in full and "b.py" not in full


def test_a_large_file_is_shown_as_a_focused_view_not_cut_off(tmp_path):
    from types import SimpleNamespace
    from asr.agent.analysis import focused_source
    from asr.agent.repair import _requested, relevant_names, repair_sources
    filler = "".join(f"def helper_{i}():\n    return {i}\n\n\n" for i in range(150))
    src = ("import asyncio\n\n\n" + filler + "class Limiter:\n    async def acquire(self):\n        await asyncio.sleep(0)\n\n"
           "    def release(self):\n        pass\n")
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "pkg" / "big.py").write_text(src)
    (tmp_path / "src" / "pkg" / "small.py").write_text("X = 1\n")
    sandbox = SimpleNamespace(path=tmp_path, exists=lambda f: (tmp_path / f).exists(),
                              read=lambda f: (tmp_path / f).read_text())
    ctx = SimpleNamespace(sandbox=sandbox)
    text, shown = focused_source(src, ["Limiter.acquire"], 12000)
    assert shown == ["Limiter"] and "async def acquire" in text and "def release" in text   # whole class, verbatim
    assert "lines" in text and "def helper_149" in text and "return 149" not in text        # outline, not the body
    names = relevant_names({"model": {"suspected_locations": [{"file": "src/pkg/big.py", "function": "Limiter.acquire"}]}},
                           "`Limiter` loses a token", "", "from pkg import (\n    Limiter,\n    Event,\n)\n")
    assert names[:2] == ["Limiter.acquire", "Limiter"] and "Event" in names
    blocks, views = repair_sources(ctx, ["src/pkg/small.py", "src/pkg/big.py"], names, {}, 4000)
    assert views["src/pkg/big.py"]["mode"] == "focused" and views["src/pkg/small.py"]["mode"] == "full"
    assert "async def acquire" in blocks and "(truncated)" not in blocks
    # a focused file may be requested again (also without the src/ prefix); a fully shown one may not
    ok, bad = _requested(ctx, {"need_files": ["pkg/big.py::helper_3", "src/pkg/small.py"]}, views)
    assert ok == {"src/pkg/big.py": ["helper_3"]} and bad == ["src/pkg/small.py"]
    blocks, views = repair_sources(ctx, ["src/pkg/big.py"], names, {"src/pkg/big.py": ["helper_3"]}, 4000)
    assert "return 3" in blocks and "async def acquire" in blocks
    blocks, views = repair_sources(ctx, ["src/pkg/big.py"], names, {"src/pkg/big.py": ["*"]}, 100_000)
    assert views["src/pkg/big.py"]["mode"] == "full" and "return 149" in blocks


def test_a_hanging_test_ends_as_timeout_and_mutant_runs_are_bounded():
    from types import SimpleNamespace
    from asr.execution.pytest_runner import HANG_MARK, baseline_seconds
    from asr.mutation.engine import MIN_MUTANT_TIMEOUT, MutationEngine
    dump = "....\n+++++++++++++++++++++++++++++++++++ Timeout ++++++++++++++++++++++++++++++++++++\n~~~ Stack of MainThread ~~~"
    assert HANG_MARK.search(dump) and not HANG_MARK.search("E   Failed: Timeout >30.0s")
    history = [{"selection": ["t.py"], "status": "pass", "seconds": 6.0},
               {"selection": ["t.py"], "status": "pass", "seconds": 40.0},
               {"selection": ["other.py"], "status": "pass", "seconds": 300.0},
               {"selection": ["t.py"], "status": "fail", "seconds": 500.0}]
    assert baseline_seconds(history, ["t.py"]) == 40.0
    engine = MutationEngine(SimpleNamespace(history=history))
    assert engine.mutant_timeout(["t.py"]) == 200.0                     # 5x the slowest passing run
    assert engine.mutant_timeout(["new.py"]) == MIN_MUTANT_TIMEOUT       # no baseline: the floor
